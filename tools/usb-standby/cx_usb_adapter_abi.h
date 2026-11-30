/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef CX_USB_ADAPTER_ABI_H
#define CX_USB_ADAPTER_ABI_H
#include "cx_usb_config_abi.h"
#include <linux/netdevice.h>
#include <linux/mii.h>
#include <linux/usb/usbnet.h>

/* The optimized PHY writer has FIVE arguments (size is constant 2).
 * The clock call targets the seven-argument implementation directly.
 * These are exact captured-image fingerprints, not upstream ABI assumptions. */
static const struct code_guard adapter_guards[] = {
	{"ax88179_suspend", 0xffffffc0004f7168UL, 240, 0x0f728360},
	{"ax88179_write_cmd_nopm.part.6", 0xffffffc0004f6078UL, 40, 0x6e3564c7},
	{"__ax88179_write_cmd", 0xffffffc0004f5588UL, 144, 0x06e5297b},
	{"usbnet_suspend", 0xffffffc0004fbf10UL, 256, 0x9c71e0e5},
};

/* Success transfers one USB-device reference. No registration or USB writes. */
static int adapter_qualify(struct usb_device **out_device, struct usbnet **out_net)
{
	struct usb_driver *driver;
	struct usb_device *device;
	struct usb_interface *intf;
	struct usbnet *net;
	unsigned int i;
	int result;
	/* usbnet_probe stores udev at private+0 and intf at private+8; the
	 * suspend caller loads driver_data at interface+0xd0. */
	BUILD_BUG_ON(offsetof(struct usbnet, udev) != 0);
	BUILD_BUG_ON(offsetof(struct usbnet, intf) != 8);
	BUILD_BUG_ON(offsetof(struct usb_interface, dev) +
		     offsetof(struct device, driver_data) != 0xd0);
	for (i = 0; i < ARRAY_SIZE(adapter_guards); i++) {
		const struct code_guard *g = &adapter_guards[i];
		unsigned long address = kallsyms_lookup_name(g->name);
		if (address != g->address ||
		    crc32_le(0, (const unsigned char *)address, g->size) != g->crc)
			return -ENODEV;
	}
	result = config_qualify(&driver, &device);
	if (result)
		return result;
	result = -ESTALE;
	device_lock(&device->dev);
	intf = device->actconfig ? device->actconfig->interface[0] : NULL;
	if (intf) {
		device_lock(&intf->dev);
		net = usb_get_intfdata(intf);
		if (intf->dev.driver == &driver->drvwrap.driver && net &&
		    net->udev == device && net->intf == intf) {
			*out_net = net;
			result = 0;
		}
		device_unlock(&intf->dev);
	}
	device_unlock(&device->dev);
	if (result)
		usb_put_dev(device);
	else
		*out_device = device;
	return result;
}
#endif
