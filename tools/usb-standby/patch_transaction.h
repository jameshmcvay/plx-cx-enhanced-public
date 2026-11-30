/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef CX_USB_PATCH_TRANSACTION_H
#define CX_USB_PATCH_TRANSACTION_H
#ifdef __KERNEL__
#include <linux/errno.h>
#else
#include <errno.h>
#endif

#define CX_MAX_PATCH_SITES 3
struct cx_patch_site {
	unsigned long address;
	unsigned int stock, hook;
};

/* Called with exception forwarding disabled and the suspend mutex held.
 * A nonzero result means the caller MUST retain its module reference.
 * This same transaction runs in the host fault-injection harness. */
static int cx_restore_owned(const struct cx_patch_site *sites, unsigned int count,
		unsigned int (*read_word)(unsigned long),
		int (*write_words)(const unsigned long *, const unsigned int *, unsigned int))
{
	unsigned long addresses[CX_MAX_PATCH_SITES];
	unsigned int words[CX_MAX_PATCH_SITES], i, observed, owned = 0;
	int result = 0, written;
	if (!count || count > CX_MAX_PATCH_SITES)
		return -EINVAL;
	for (i = 0; i < count; i++) {
		observed = read_word(sites[i].address);
		if (observed == sites[i].hook) {
			addresses[owned] = sites[i].address;
			words[owned++] = sites[i].stock;
		} else if (observed != sites[i].stock) {
			result = -ESTALE;
		}
	}
	/* Restore owned sites even if another site has a foreign instruction. */
	if (owned) {
		written = write_words(addresses, words, owned);
		if (written && !result)
			result = written;
	}
	for (i = 0; i < count; i++)
		if (read_word(sites[i].address) != sites[i].stock && !result)
			result = -EIO;
	return result;
}
#endif
