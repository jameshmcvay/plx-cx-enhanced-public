.syntax unified
.thumb
.arch armv7-a
.text
.global arc_post_connect
.type arc_post_connect, %function
.thumb_func
arc_post_connect:
    push {r4, r5, r6, lr}
    ldr r4, [sp, #0x34]   /* caller's output index: 3 = ARC */
    mov r5, r1            /* ES renderer handle */
    blx connect_output
    cmp r0, #0
    blt done
    cmp r4, #3
    bne done
    mov r6, r0
    mov r0, r5
    movs r1, #0
    blx set_protect_mode
    mov r0, r6
 done:
    pop {r4, r5, r6, pc}
.size arc_post_connect, .-arc_post_connect
