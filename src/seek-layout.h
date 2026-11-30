/* Exact loaded-ELF identity gate for the CX seek ABI; no vendor code is included.
 * Both inspected ARM DSOs map their ELF header and GNU build-id note in the first page.
 * A mismatch (including another note layout) must retain the reload fallback. */
#ifndef PLX_SEEK_LAYOUT_H
#define PLX_SEEK_LAYOUT_H
#include <stddef.h>
#include <string.h>
static int seek_layout_build_matches(const unsigned char *page, size_t size,
                                      const unsigned char build_id[20]) {
    static const unsigned char ident[] = {0x7f, 'E', 'L', 'F', 1, 1, 1};
    static const unsigned char note[] = {4,0,0,0,20,0,0,0,3,0,0,0,'G','N','U',0};
    return page && size >= 0x138 && !memcmp(page, ident, sizeof ident)
        && page[16] == 3 && page[17] == 0 /* ET_DYN */
        && page[18] == 40 && page[19] == 0 /* EM_ARM */
        && !memcmp(page + 0x114, note, sizeof note)
        && !memcmp(page + 0x124, build_id, 20);
}
#endif
