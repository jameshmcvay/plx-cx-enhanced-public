/* SPDX-License-Identifier: GPL-2.0-only */
#include <assert.h>
#include <stdio.h>
#include "patch_transaction.h"

static const struct cx_patch_site sites[] = {{0, 10, 20}, {1, 11, 21}, {2, 12, 22}};
static unsigned int memory[3], writes;
static int fail_after = -1, false_success;

static unsigned int read_word(unsigned long address)
{
	assert(address < 3);
	return memory[address];
}

static int write_words(const unsigned long *addresses, const unsigned int *words,
		       unsigned int count)
{
	unsigned int i;
	for (i = 0; i < count; i++) {
		assert(addresses[i] < 3);
		/* No foreign instruction may enter the write set. */
		assert(memory[addresses[i]] == sites[addresses[i]].hook);
		assert(words[i] == sites[addresses[i]].stock);
		if ((int)i == fail_after)
			return false_success ? 0 : -EFAULT;
		memory[addresses[i]] = words[i];
		writes++;
	}
	return 0;
}

int main(void)
{
	unsigned int combination, i, state, foreign, expected_writes;
	int result;
	for (combination = 0; combination < 27; combination++) {
		state = combination;
		foreign = expected_writes = writes = 0;
		for (i = 0; i < 3; i++, state /= 3) {
			memory[i] = state % 3 == 0 ? sites[i].stock :
				state % 3 == 1 ? sites[i].hook : 99;
			foreign += memory[i] == 99;
			expected_writes += memory[i] == sites[i].hook;
		}
		result = cx_restore_owned(sites, 3, read_word, write_words);
		assert(result == (foreign ? -ESTALE : 0));
		assert(writes == expected_writes);
		for (i = 0; i < 3; i++)
			assert(memory[i] == sites[i].stock || memory[i] == 99);
	}
	/* Stop after each possible partial write, including a lying success. The
	 * failed transaction may not release the pin; a later retry must finish. */
	for (false_success = 0; false_success <= 1; false_success++) {
		int stop;
		for (stop = 0; stop < 3; stop++) {
			for (i = 0; i < 3; i++) memory[i] = sites[i].hook;
			fail_after = stop;
			result = cx_restore_owned(sites, 3, read_word, write_words);
			assert(result == (false_success ? -EIO : -EFAULT));
			fail_after = -1;
			assert(cx_restore_owned(sites, 3, read_word, write_words) == 0);
			for (i = 0; i < 3; i++) assert(memory[i] == sites[i].stock);
		}
	}
	assert(cx_restore_owned(sites, 0, read_word, write_words) == -EINVAL);
	assert(cx_restore_owned(sites, 4, read_word, write_words) == -EINVAL);
	puts("PASS: 27 ownership combinations, partial patch failures and readback failures");
	return 0;
}
