// SPDX-License-Identifier: GPL-2.0-only
#ifndef CX_USB_CONFIG_ABI_H
#define CX_USB_CONFIG_ABI_H
#include "cx_usb_abi.h"
#include <linux/usb.h>

/* Captured CX Image SHA256 is pinned by audit_kernel.py. Register/probe code
 * proves driver/interface offsets; reset-and-verify proves USB device/config
 * offsets. Do not substitute an unqualified upstream struct layout. */
static const struct code_guard config_guards[] = {
	{"usb_register_driver", 0xffffffc000511808UL, 320, 0xc1bf9cf2},
	{"usb_deregister", 0xffffffc000b2c298UL, 220, 0xf59e7707},
	{"usb_probe_interface", 0xffffffc0005124e8UL, 744, 0x577b412b},
	{"usb_unbind_interface", 0xffffffc000511db8UL, 632, 0xc9eef654},
	{"usb_driver_set_configuration", 0xffffffc00050f0a8UL, 200, 0x77b667ad},
	{"usbnet_probe", 0xffffffc0004fb3b0UL, 1888, 0x107f11d5},
	{"driver_unregister", 0xffffffc000475490UL, 80, 0x67f8aebe},
	{"driver_detach", 0xffffffc000474aa0UL, 192, 0xec9112fd},
	{"wait_for_device_probe", 0xffffffc000473d88UL, 112, 0x54d66ad5},
	{"usb_for_each_dev", 0xffffffc0005009a8UL, 48, 0x5064e8d6},
	{"usb_reset_and_verify_device", 0xffffffc000504050UL, 1712, 0xb3e9d097},
};

struct config_scope {
	struct usb_device *target;
	unsigned int products, bound;
	bool other_bound;
};

static int config_find_device(struct usb_device *dev, void *data)
{
	struct config_scope *scope = data;
	if (le16_to_cpu(dev->descriptor.idVendor) != 0x0b95 ||
	    le16_to_cpu(dev->descriptor.idProduct) != 0x1790)
		return 0;
	scope->products++;
	if (!strcmp(dev_name(&dev->dev), "4-1") &&
	    le16_to_cpu(dev->descriptor.bcdDevice) == 0x0200) {
		if (scope->target)
			return -EEXIST;
		scope->target = usb_get_dev(dev);
	}
	return 0;
}

static int config_count_bound(struct device *dev, void *data)
{
	struct config_scope *scope = data;
	scope->bound++;
	if (dev->parent != &scope->target->dev)
		scope->other_bound = true;
	return 0;
}

/* Success transfers one target reference to the caller. No bind/unbind/write. */
static int config_qualify(struct usb_driver **out_driver,
			  struct usb_device **out_target)
{
	struct config_scope scope = {0};
	struct usb_driver *driver;
	struct bus_type *bus;
	struct device *phy_dev;
	struct lg1k_usbphy *phy;
	unsigned long irqflags;
	unsigned int i;
	int result;
	bool empty;

	BUILD_BUG_ON(sizeof(struct usb_driver) != 0xf0);
	BUILD_BUG_ON(offsetof(struct usb_driver, probe) != 8);
	BUILD_BUG_ON(offsetof(struct usb_driver, id_table) != 0x48);
	BUILD_BUG_ON(offsetof(struct usb_driver, dynids) != 0x50);
	BUILD_BUG_ON(offsetof(struct usb_dynids, list) != 8);
	BUILD_BUG_ON(offsetof(struct usb_driver, drvwrap) != 0x68);
	BUILD_BUG_ON(offsetof(struct usbdrv_wrap, driver) != 0);
	BUILD_BUG_ON(offsetof(struct device_driver, owner) != 0x10);
	BUILD_BUG_ON(offsetof(struct device_driver, mod_name) != 0x18);
	BUILD_BUG_ON(offsetof(struct usb_interface, dev) != 0x30);
	BUILD_BUG_ON(offsetof(struct device, parent) != 0);
	BUILD_BUG_ON(offsetof(struct usb_device, dev) != 0x90);
	BUILD_BUG_ON(offsetof(struct usb_device, parent) != 0x38);
	BUILD_BUG_ON(offsetof(struct usb_device, descriptor) != 0x338);
	BUILD_BUG_ON(offsetof(struct usb_device, config) != 0x358);
	BUILD_BUG_ON(offsetof(struct usb_device, actconfig) != 0x360);
	BUILD_BUG_ON(offsetof(struct usb_device, serial) != 0x490);
	BUILD_BUG_ON(offsetof(struct usb_host_config, desc) != 0);
	BUILD_BUG_ON(offsetof(struct usb_host_config, interface) != 0x98);
	BUILD_BUG_ON(sizeof(struct usb_host_config) != 0x2a8);
	result = cx_qualify(&phy_dev, &phy);
	if (result)
		return result;
	put_device(phy_dev);
	for (i = 0; i < ARRAY_SIZE(config_guards); i++) {
		const struct code_guard *g = &config_guards[i];
		unsigned long address = kallsyms_lookup_name(g->name);
		if (address != g->address ||
		    crc32_le(0, (const unsigned char *)address, g->size) != g->crc) {
			pr_err("cx_usb_config: REFUSED code mismatch: %s\n", g->name);
			return -ENODEV;
		}
	}
	driver = (void *)kallsyms_lookup_name("ax88179_178a_driver");
	bus = (void *)kallsyms_lookup_name("usb_bus_type");
	if ((unsigned long)bus != 0xffffffc001816578UL ||
	    (unsigned long)driver != 0xffffffc0018156c0UL ||
	    (unsigned long)driver->name != 0xffffffc0013145e0UL ||
	    strcmp(driver->name, "ax88179_178a") ||
	    (unsigned long)driver->probe != 0xffffffc0004fb3b0UL ||
	    (unsigned long)driver->disconnect != 0xffffffc0004f93d8UL ||
	    (unsigned long)driver->suspend != 0xffffffc0004f7168UL ||
	    (unsigned long)driver->resume != 0xffffffc0004f60e0UL ||
	    driver->reset_resume != driver->resume ||
	    (unsigned long)driver->id_table != 0xffffffc000ddb918UL ||
	    driver->drvwrap.driver.owner || !driver->drvwrap.driver.mod_name ||
	    strcmp(driver->drvwrap.driver.mod_name, driver->name) ||
	    driver_find(driver->name, bus) != &driver->drvwrap.driver)
		return -ESTALE;
	spin_lock_irqsave(&driver->dynids.lock, irqflags);
	empty = list_empty(&driver->dynids.list);
	spin_unlock_irqrestore(&driver->dynids.lock, irqflags);
	if (!empty)
		return -EBUSY; /* Deregistration would discard these user-added IDs. */
	result = usb_for_each_dev(&scope, config_find_device);
	if (result || scope.products != 1 || !scope.target) {
		result = result ? result : -ENODEV;
		goto fail;
	}
	device_lock(&scope.target->dev);
	if (!scope.target->parent || scope.target->parent->parent ||
	    strcmp(dev_name(&scope.target->parent->dev), "usb4") ||
	    !scope.target->serial || !scope.target->serial[0] ||
	    strnlen(scope.target->serial, 65) > 64 ||
	    !scope.target->actconfig ||
	    scope.target->actconfig->desc.bConfigurationValue != 1 ||
	    scope.target->actconfig->desc.bNumInterfaces != 1) {
		result = -ENODEV;
	} else {
		result = driver_for_each_device(&driver->drvwrap.driver, NULL,
					       &scope, config_count_bound);
		if (!result && (scope.bound != 1 || scope.other_bound))
			result = -EBUSY;
	}
	device_unlock(&scope.target->dev);
	if (result)
		goto fail;
	*out_driver = driver;
	*out_target = scope.target;
	return 0;
fail:
	if (scope.target)
		usb_put_dev(scope.target);
	return result;
}
#endif
