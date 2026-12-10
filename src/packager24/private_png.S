.syntax unified
.arm
.section .text.entry,"ax",%progbits
.global entry
entry:
    push {r0-r3,r4,lr}
    adr r0, entry
    ldr ip, =0x41f1000
    sub r0,r0,ip
    bl setup
    cmp r0,#0
    pop {r0-r3,r4,lr}
    movne r0,#1
    bxne lr
    /* Replay the three overwritten ARM instructions, including frame setup. */
    push {r4-r11,lr}
    add fp,sp,#0x1c
    sub sp,sp,#0xc
    ldr ip,1f
    add pc,pc,ip
1:  .word 0x1a04150 - (0x41f1000 + (. - entry) + 4)
    .ltorg

.org 0x80
.global entry_recharge_icon
entry_recharge_icon:
    push {r0-r3,r4,lr}
    adr r0, entry
    ldr ip, =0x41f1000
    sub r0, r0, ip
    bl local_recharge_icon
    cmp r0, #0
    strne r0, [sp]
    pop {r0-r3,r4,lr}
    bxne lr
    /* Replay the three overwritten instructions of GetPriceTierPicPath. */
    push {r4,r5,r6,r7,fp,lr}
    add fp,sp,#0x10
    ldr r0, 2f
    ldr ip, 3f
    add pc,pc,ip
2:  .word 0x026ba3f8
3:  .word 0x1d6749c - (0x41f1000 + (. - entry) + 4)
    .ltorg

.org 0x100
.global entry_recharge_click
entry_recharge_click:
    push {r4,lr}
    mov r2, r3
    mov r1, r0
    adr r0, entry
    ldr ip, =0x41f1000
    sub r0, r0, ip
    bl local_recharge_click
    pop {r4,pc}
    .ltorg
