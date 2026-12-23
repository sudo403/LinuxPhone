/* SPDX-License-Identifier: GPL-2.0-only */
/* Test only: builds the gs101-mfc driver against a simulated codec (x86, VM) */
#ifndef MFC_SIM_SHIM_H
#define MFC_SIM_SHIM_H

#include <linux/clk.h>
#include <linux/dma-mapping.h>
#include <linux/interrupt.h>
#include <linux/io.h>
#include <linux/iommu.h>
#include <linux/iopoll.h>
#include <linux/platform_device.h>

u32 sim_readl(const void __iomem *addr);
void sim_writel(u32 val, void __iomem *addr);
void __iomem *sim_regs(struct platform_device *pdev);
int sim_request_irq(irq_handler_t fn, void *data);
void sim_free_irq(void);
void sim_enable_irq(void);
void sim_disable_irq(void);
struct iommu_domain *sim_domain(struct device *dev);
ssize_t sim_iommu_map(unsigned long iova, struct sg_table *sgt);
size_t sim_iommu_unmap(unsigned long iova, size_t size);
int sim_clk_set_rate(unsigned long rate);

#undef readl
#undef writel
#define readl(a)		sim_readl(a)
#define writel(v, a)		sim_writel(v, a)
#define devm_platform_ioremap_resource(p, i)	sim_regs(p)
#define platform_get_irq(p, i)			77
#define devm_request_irq(d, irq, fn, fl, name, data)	sim_request_irq(fn, data)
#define enable_irq(irq)		sim_enable_irq()
#define disable_irq(irq)	sim_disable_irq()
#define iommu_get_domain_for_dev(d)		sim_domain(d)
#define iommu_map_sgtable(dom, iova, sgt, prot)	sim_iommu_map(iova, sgt)
#define iommu_unmap(dom, iova, size)		sim_iommu_unmap(iova, size)
#define devm_clk_get(d, n)	((struct clk *)NULL)
#define clk_set_rate(c, r)	sim_clk_set_rate(r)

#endif
