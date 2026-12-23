// SPDX-License-Identifier: GPL-2.0-only
/*
 * Simulated MFC for tests in a virtual machine: registers in memory, power
 * domain with checks, interrupt. The firmware runs in user space
 * (mfc-fw-sim), which reads commands from /dev/mfc-sim and maps the registers.
 */
#include <linux/clk.h>
#include <linux/dma-mapping.h>
#include <linux/delay.h>
#include <linux/interrupt.h>
#include <linux/iommu.h>
#include <linux/miscdevice.h>
#include <linux/mm.h>
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/pm_runtime.h>
#include <linux/poll.h>
#include <linux/vmalloc.h>

#define REG_SIZE 0x10000

static struct platform_device *pdev_sim;
static u32 *regs;
static bool powered;
static DEFINE_SPINLOCK(irq_lock);
static irq_handler_t irq_fn;
static void *irq_data;
static int irq_depth = 1;	/* NO_AUTOEN */
static bool irq_pending;
static DECLARE_WAIT_QUEUE_HEAD(cmd_wq);
static u32 events;		/* 1 = start, 2 = command, 4 = power lost */
static DEFINE_SPINLOCK(ev_lock);
static struct iommu_domain domain = { .type = IOMMU_DOMAIN_DMA };
static unsigned int bugs;
module_param(bugs, uint, 0444);
static unsigned long rate;
module_param(rate, ulong, 0444);
static unsigned int power_cycles;
module_param(power_cycles, uint, 0444);

#define SIM_BUG(fmt, ...) do { bugs++; WARN(1, "SIM-BUG: " fmt, ##__VA_ARGS__); } while (0)

static void sim_event(u32 ev)
{
	unsigned long flags;

	spin_lock_irqsave(&ev_lock, flags);
	events |= ev;
	spin_unlock_irqrestore(&ev_lock, flags);
	wake_up_interruptible(&cmd_wq);
}

static unsigned long reg_off(const void __iomem *addr)
{
	return (unsigned long)addr - (unsigned long)regs;
}

u32 sim_readl(const void __iomem *addr)
{
	unsigned long off = reg_off(addr);

	if (off >= REG_SIZE || off & 3) {
		SIM_BUG("read at %#lx\n", off);
		return ~0;
	}
	if (!READ_ONCE(powered)) {
		SIM_BUG("read of %#lx without power\n", off);
		return ~0;
	}
	return READ_ONCE(regs[off / 4]);
}
EXPORT_SYMBOL_GPL(sim_readl);

void sim_writel(u32 val, void __iomem *addr)
{
	unsigned long off = reg_off(addr);

	if (off >= REG_SIZE || off & 3) {
		SIM_BUG("write at %#lx\n", off);
		return;
	}
	if (!READ_ONCE(powered)) {
		SIM_BUG("write of %#lx without power\n", off);
		return;
	}
	WRITE_ONCE(regs[off / 4], val);
	smp_mb();
	if (off == 0x0000 && val)
		sim_event(1);
	if (off == 0x0044 && val)
		sim_event(2);
}
EXPORT_SYMBOL_GPL(sim_writel);

void __iomem *sim_regs(struct platform_device *pdev)
{
	return (void __iomem *)regs;
}
EXPORT_SYMBOL_GPL(sim_regs);

static void sim_irq(void)
{
	unsigned long flags;

	spin_lock_irqsave(&irq_lock, flags);
	if (!irq_fn || irq_depth || !powered)
		irq_pending = true;
	else
		irq_fn(77, irq_data);
	spin_unlock_irqrestore(&irq_lock, flags);
}

int sim_request_irq(irq_handler_t fn, void *data)
{
	irq_fn = fn;
	irq_data = data;
	irq_depth = 1;
	irq_pending = false;
	return 0;
}
EXPORT_SYMBOL_GPL(sim_request_irq);

void sim_enable_irq(void)
{
	unsigned long flags;

	spin_lock_irqsave(&irq_lock, flags);
	if (irq_depth <= 0)
		SIM_BUG("unbalanced enable_irq\n");
	else if (!--irq_depth && irq_pending) {
		irq_pending = false;
		irq_fn(77, irq_data);
	}
	spin_unlock_irqrestore(&irq_lock, flags);
}
EXPORT_SYMBOL_GPL(sim_enable_irq);

void sim_disable_irq(void)
{
	unsigned long flags;

	might_sleep();
	spin_lock_irqsave(&irq_lock, flags);
	irq_depth++;
	spin_unlock_irqrestore(&irq_lock, flags);
}
EXPORT_SYMBOL_GPL(sim_disable_irq);

struct iommu_domain *sim_domain(struct device *dev)
{
	return &domain;
}
EXPORT_SYMBOL_GPL(sim_domain);

ssize_t sim_iommu_map(unsigned long iova, struct sg_table *sgt)
{
	struct scatterlist *sg;
	ssize_t sum = 0;
	int i;

	for_each_sgtable_sg(sgt, sg, i)
		sum += sg->length;
	pr_info("mfc-sim: firmware mapped at %#lx, %zd bytes\n", iova, sum);
	return sum;
}
EXPORT_SYMBOL_GPL(sim_iommu_map);

size_t sim_iommu_unmap(unsigned long iova, size_t size)
{
	return size;
}
EXPORT_SYMBOL_GPL(sim_iommu_unmap);

int sim_clk_set_rate(unsigned long r)
{
	might_sleep();
	if (!powered)
		SIM_BUG("clock set without power\n");
	rate = r;
	return 0;
}
EXPORT_SYMBOL_GPL(sim_clk_set_rate);

/* ---- power domain ---- */

static int sim_rt_suspend(struct device *dev)
{
	int ret = pm_generic_runtime_suspend(dev);

	if (ret)
		return ret;
	if (!irq_depth)
		SIM_BUG("interrupt enabled without power\n");
	powered = false;
	memset(regs, 0xa5, REG_SIZE);
	sim_event(4);
	return 0;
}

static int sim_rt_resume(struct device *dev)
{
	int ret;

	/* the "firmware" must have seen the loss of power */
	wait_event_timeout(cmd_wq, !(READ_ONCE(events) & 4), HZ);
	memset(regs, 0, REG_SIZE);
	powered = true;
	power_cycles++;
	ret = pm_generic_runtime_resume(dev);
	if (ret)
		powered = false;
	return ret;
}

static struct dev_pm_domain sim_pmdom = {
	.ops = {
		RUNTIME_PM_OPS(sim_rt_suspend, sim_rt_resume, NULL)
		SYSTEM_SLEEP_PM_OPS(pm_generic_suspend, pm_generic_resume)
	},
};

/*
 * System sleep of this device alone: a real one would also stop the firmware
 * process and the root file system.
 */
static int sim_syssleep(const char *val, const struct kernel_param *kp)
{
	struct device *dev = &pdev_sim->dev;
	int ret;

	pm_runtime_get_noresume(dev);
	device_lock(dev);
	ret = dev->driver ? dev->driver->pm->suspend(dev) : -ENODEV;
	if (!ret) {
		if (!pm_runtime_status_suspended(dev))
			SIM_BUG("active in system sleep\n");
		msleep(300);
		ret = dev->driver->pm->resume(dev);
	}
	device_unlock(dev);
	pm_runtime_put(dev);
	return ret;
}
static const struct kernel_param_ops sleep_ops = { .set = sim_syssleep };
module_param_cb(syssleep, &sleep_ops, NULL, 0200);

/* ---- the firmware's side ---- */

static ssize_t sim_read(struct file *file, char __user *buf, size_t len, loff_t *pos)
{
	unsigned long flags;
	u32 ev;
	int ret;

	if (len < 4)
		return -EINVAL;
	ret = wait_event_interruptible(cmd_wq, READ_ONCE(events));
	if (ret)
		return ret;
	spin_lock_irqsave(&ev_lock, flags);
	ev = events;
	events = 0;
	spin_unlock_irqrestore(&ev_lock, flags);
	wake_up_all(&cmd_wq);
	return copy_to_user(buf, &ev, 4) ? -EFAULT : 4;
}

/* interrupt; ignored if the power has gone */
static ssize_t sim_write(struct file *file, const char __user *buf, size_t len, loff_t *pos)
{
	sim_irq();
	return len;
}

static int sim_mmap(struct file *file, struct vm_area_struct *vma)
{
	return remap_vmalloc_range(vma, regs, 0);
}

static const struct file_operations sim_fops = {
	.owner = THIS_MODULE,
	.read = sim_read,
	.write = sim_write,
	.mmap = sim_mmap,
};

static struct miscdevice sim_misc = {
	.minor = MISC_DYNAMIC_MINOR,
	.name = "mfc-sim",
	.fops = &sim_fops,
};

static int __init sim_init(void)
{
	int ret;

	regs = vmalloc_user(REG_SIZE);
	if (!regs)
		return -ENOMEM;
	ret = misc_register(&sim_misc);
	if (ret)
		goto err;
	pdev_sim = platform_device_alloc("gs101-mfc", PLATFORM_DEVID_NONE);
	if (!pdev_sim) {
		ret = -ENOMEM;
		goto err_misc;
	}
	pdev_sim->dev.pm_domain = &sim_pmdom;
	ret = platform_device_add(pdev_sim);
	if (!ret)
		return 0;
	platform_device_put(pdev_sim);
err_misc:
	misc_deregister(&sim_misc);
err:
	vfree(regs);
	return ret;
}

static void __exit sim_exit(void)
{
	platform_device_unregister(pdev_sim);
	misc_deregister(&sim_misc);
	vfree(regs);
}
module_init(sim_init);
module_exit(sim_exit);
MODULE_DESCRIPTION("Simulated MFC for tests");
MODULE_LICENSE("GPL");
