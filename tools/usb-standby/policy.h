/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef CX_USB_POLICY_H
#define CX_USB_POLICY_H

/* Used by both the actual hook and the host boundary tests. */
static inline int cx_keep_vbus(int armed, int normal_suspend, int identity_match,
		int id, int gpio, int overcurrent_gpio, int requested)
{
	return armed && normal_suspend && identity_match && id == 2 && gpio == 90 &&
		overcurrent_gpio == 91 && requested == 0;
}

/* Only called at the two qualified ASIX system-suspend call sites. Retain
 * network quiescence: writes disabling RX (0x22/0x0b) are never exempt. */
static inline int cx_keep_adapter_power(int armed, int normal_suspend,
		int identity_match, unsigned int command, unsigned int reg,
		unsigned int index, unsigned int size, int in_pm, unsigned int value)
{
	if (!armed || !normal_suspend || !identity_match || command != 1 || in_pm != 1)
		return 0;
	return (reg == 0x26 && index == 2 && size == 2 && (value & 0x30) == 0x30) ||
		(reg == 0x33 && index == 1 && size == 1 && value == 0);
}

static inline int cx_encode_bl(unsigned long from, unsigned long to,
		unsigned int *instruction)
{
	unsigned long distance, immediate;
	if ((from | to) & 3)
		return 0;
	if (to >= from) {
		distance = to - from;
		if (distance >= (1UL << 27))
			return 0;
		immediate = distance >> 2;
	} else {
		distance = from - to;
		if (distance > (1UL << 27))
			return 0;
		immediate = (0x4000000UL - (distance >> 2)) & 0x3ffffff;
	}
	*instruction = 0x94000000 | (unsigned int)immediate;
	return 1;
}
#endif
