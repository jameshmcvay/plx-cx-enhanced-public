// SPDX-License-Identifier: GPL-2.0-only
#ifndef CX_USB_ABI_H
#define CX_USB_ABI_H
#include <linux/module.h>
#include <linux/init.h>
#include <linux/kallsyms.h>
#include <linux/crc32.h>
#include <linux/platform_device.h>
#include <linux/usb/phy.h>
#include "drivers/usb/phy/phy-lg1k-usb.h"

struct code_guard {
	const char *name;
	unsigned long address;
	size_t size;
	u32 crc;
};

/* CRC32-le with initial value zero; full image SHA256 is checked by the host.
 * These are fingerprints, not recovered vendor code. See audit_kernel.py. */
static const struct code_guard guards[] = {
	{"lg1k_usb2_suspend_late", 0xffffffc00051e720UL, 456, 0x86cbbf84},
	{"lg1k_usbphy_set_vbus", 0xffffffc00051e360UL, 384, 0x0d7befad},
	{"lg1k_usb2_resume", 0xffffffc00051e998UL, 536, 0xfe98fc60},
	{"aarch64_insn_patch_text_sync", 0xffffffc000093f38UL, 64, 0xf6f4b02f},
	{"pm_suspend", 0xffffffc0000e9df8UL, 1568, 0xbfe79d9d},
};

static int cx_qualify(struct device **out_dev, struct lg1k_usbphy **out_phy)
{
	struct device *dev;
	struct lg1k_usbphy *phy;
	unsigned int i;
	int result = -ENODEV;

	/* Stock a8303.ko + captured driver instructions establish these layouts. */
	BUILD_BUG_ON(sizeof(struct module) != 768);
	BUILD_BUG_ON(offsetof(struct module, init) != 0x158);
	BUILD_BUG_ON(offsetof(struct module, exit) != 0x2d8);
	BUILD_BUG_ON(sizeof(struct lg1k_usbphy) != 0x148);
	BUILD_BUG_ON(offsetof(struct lg1k_usbphy, dev) != 0xb0);
	BUILD_BUG_ON(offsetof(struct lg1k_usbphy, ctl_gpio) != 0x12c);
	BUILD_BUG_ON(offsetof(struct lg1k_usbphy, ocd_gpio) != 0x130);
	BUILD_BUG_ON(offsetof(struct device, driver_data) != 0xa0);
	BUILD_BUG_ON(offsetof(struct device, mutex) != 0x60);
	BUILD_BUG_ON(offsetof(struct device, driver) != 0x90);
	if (kallsyms_lookup_name("_text") != 0xffffffc000088000UL ||
	    kallsyms_lookup_name("pm_mutex") != 0xffffffc0017af0c0UL)
		return -ENODEV;

	for (i = 0; i < ARRAY_SIZE(guards); i++) {
		const struct code_guard *g = &guards[i];
		unsigned long address = kallsyms_lookup_name(g->name);
		if (address != g->address ||
		    crc32_le(0, (const unsigned char *)address, g->size) != g->crc) {
			pr_err("cx_usb_guard: REFUSED code mismatch: %s\n", g->name);
			return -ENODEV;
		}
	}
	if (READ_ONCE(*(u32 *)0xffffffc00051e824UL) != 0x97fffecf)
		return -ENODEV;

	dev = bus_find_device_by_name(&platform_bus_type, NULL, "lg1k-usb2phy.2");
	if (!dev)
		return -ENODEV;
	/* Serialize against driver bind/unbind while inspecting driver-owned data. */
	device_lock(dev);
	phy = dev_get_drvdata(dev);
	if (dev->driver && phy && phy->dev == dev && phy->id == 2 &&
	    phy->ctl_gpio == 90 && phy->ocd_gpio == 91) {
		pr_info("cx_usb_guard: PASS live code, module ABI and PHY identity; id=2 ctrl=90 ocd=91\n");
		result = 0;
	} else {
		pr_err("cx_usb_guard: REFUSED PHY identity mismatch\n");
	}
	device_unlock(dev);
	if (result) {
		put_device(dev);
	} else {
		*out_dev = dev;
		*out_phy = phy;
	}
	return result;
}

#endif
