// SPDX-License-Identifier: GPL-2.0
/*
 * fake-sensorservice - Pixel 6 (postmarketOS): placeholder for Android's
 * android.frameworks.sensorservice.ISensorManager/default. Broadcom's gpsd waits
 * for this service; if it is missing (NULL), gpsd reports it as dead and retries
 * in an endless loop. This service exists, never dies and answers every request
 * with EX_UNSUPPORTED_OPERATION.
 *
 * libbinder_ndk is used via dlopen (AServiceManager_* and ABinderProcess_* are
 * not in the public NDK).
 */
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>

typedef struct AIBinder AIBinder;
typedef struct AIBinder_Class AIBinder_Class;
typedef struct AParcel AParcel;
typedef int32_t binder_status_t;
typedef uint32_t transaction_code_t;

#define EX_UNSUPPORTED_OPERATION	(-7)
#define STATUS_OK			0

static binder_status_t (*p_writeInt32)(AParcel *, int32_t);

static void *on_create(void *args) { return args; }
static void on_destroy(void *data) { (void)data; }

static binder_status_t on_transact(AIBinder *b, transaction_code_t code,
				   const AParcel *in, AParcel *out)
{
	(void)b; (void)in;
	fprintf(stderr, "fake-sensorservice: call %u -> not supported\n", code);
	/* AIDL status header: exception, message (null), stack trace header 0 */
	p_writeInt32(out, EX_UNSUPPORTED_OPERATION);
	p_writeInt32(out, -1);
	p_writeInt32(out, 0);
	return STATUS_OK;
}

#define SYM(name) do { \
	*(void **)&p_##name = dlsym(h, #name); \
	if (!p_##name) { fprintf(stderr, "fake-sensorservice: %s missing\n", #name); return 1; } \
} while (0)

int main(void)
{
	AIBinder_Class *(*p_AIBinder_Class_define)(const char *, void *(*)(void *),
		void (*)(void *), binder_status_t (*)(AIBinder *, transaction_code_t,
		const AParcel *, AParcel *));
	AIBinder *(*p_AIBinder_new)(const AIBinder_Class *, void *);
	int32_t (*p_AServiceManager_addService)(AIBinder *, const char *);
	void (*p_ABinderProcess_setThreadPoolMaxThreadCount)(uint32_t);
	void (*p_ABinderProcess_joinThreadPool)(void);
	void *h = dlopen("libbinder_ndk.so", RTLD_NOW);
	const char *name = "android.frameworks.sensorservice.ISensorManager/default";
	AIBinder_Class *cls;
	AIBinder *svc;
	int32_t ex;

	if (!h) {
		fprintf(stderr, "fake-sensorservice: dlopen: %s\n", dlerror());
		return 1;
	}
	*(void **)&p_writeInt32 = dlsym(h, "AParcel_writeInt32");
	if (!p_writeInt32)
		return 1;
	SYM(AIBinder_Class_define);
	SYM(AIBinder_new);
	SYM(AServiceManager_addService);
	SYM(ABinderProcess_setThreadPoolMaxThreadCount);
	SYM(ABinderProcess_joinThreadPool);

	cls = p_AIBinder_Class_define("android.frameworks.sensorservice.ISensorManager",
				      on_create, on_destroy, on_transact);
	svc = p_AIBinder_new(cls, NULL);
	ex = p_AServiceManager_addService(svc, name);
	fprintf(stderr, "fake-sensorservice: addService(%s) = %d\n", name, ex);
	if (ex)
		return 1;
	p_ABinderProcess_setThreadPoolMaxThreadCount(0);
	p_ABinderProcess_joinThreadPool();
	return 0;
}
