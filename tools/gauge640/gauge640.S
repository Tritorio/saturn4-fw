@ Strain-gauge board patch "640 Hz": CS1237 at 640 Hz, rolling mean of 32 conversions for chitu (replaces the 'latest' value),
@ min / max / count of the raw conversions since the last latch on a new command.  Linked at 0x080077a8 = appended after the stock image
@ (the stock image has NO free space: the 'dead function' of the first attempt was HAL_GPIO_Init).  See docs/strain_gauge_640hz.txt.  Thumb-1 (Cortex-M0+).
@
@ State at BASE (all words), written only by the main loop (sampler and UART handler never run concurrently):
@   +0x00 idx   +0x04 sum   +0x08 min   +0x0c max   +0x10 cnt   +0x14 latched min   +0x18 latched max   +0x1c latched cnt
@   +0x20 first-sample flag   +0x24 / +0x28 the two previous raw samples (median of 3)   +0x40 ring[32]
        .syntax unified
        .cpu cortex-m0plus
        .thumb
        .equ BASE,     0x20001000
        .equ INITGPIO, 0x08004aa1
        .equ WRITECFG, 0x08004995
        .equ GETTER,   0x08004acd
        .ifndef CFG_BYTE
        .equ CFG_BYTE, 0x2c                @ CS1237 config: 0x2c = 640 Hz, 0x1c = 40 Hz (PGA 128, channel A)
        .endif
        .ifndef SHIFT
        .equ SHIFT, 5                      @ rolling mean of 1 << SHIFT conversions (5 = 32 at 640 Hz = 50 ms; 0 = no averaging)
        .endif
        .equ RING_N,    (1 << SHIFT)
        .equ RING_MASK, (1 << SHIFT) - 1
        .text
        .align 1

@ ---- readsafe: wait for DRDY (PA6 low) by spinning on GPIOA IDR, then the stock Read.  The stock Read polls DRDY with HAL_Delay(1) (1-2 ms): at 640 Hz
@      (1.56 ms period) its start phase drifts and sometimes lands just before the next conversion completes, which garbles the bits (seen: ~4 bad
@      conversions per second, several in a row).  Here the read starts within ~30 us of the DRDY edge, the whole read takes ~100 us of the 1.56 ms.
        .global readsafe
        .thumb_func
readsafe:
        push    {lr}
        ldr     r3, =0x08004835         @ 0x08004834: PA6 as an input (the previous read left it as an output, high)
        blx     r3
        ldr     r3, =0x50000010         @ GPIOA IDR
        ldr     r2, =40000              @ give up after a few ms (the stock Read has its own 300 ms timeout)
1:      ldr     r0, [r3]
        movs    r1, #0x40
        tst     r0, r1
        beq     2f
        subs    r2, #1
        bne     1b
2:      ldr     r3, =0x080048b5         @ the stock Read
        blx     r3
        pop     {pc}
        .ltorg

@ ---- called by the patched init wrapper (0x08004ad8) instead of the GPIO init: GPIO init, config 640 Hz, state init ----
        .global newinit
        .thumb_func
newinit:
        push    {r4, lr}
        ldr     r3, =INITGPIO
        blx     r3
        movs    r0, #CFG_BYTE
        ldr     r3, =WRITECFG
        blx     r3
        ldr     r4, =BASE
        movs    r0, #0
        str     r0, [r4, #0x00]
        str     r0, [r4, #0x04]
        str     r0, [r4, #0x10]
        str     r0, [r4, #0x14]
        str     r0, [r4, #0x18]
        str     r0, [r4, #0x1c]
        ldr     r0, =0x7fffffff
        str     r0, [r4, #0x08]
        ldr     r0, =0x80000000
        str     r0, [r4, #0x0c]
        movs    r0, #1
        str     r0, [r4, #0x20]
        pop     {r4, pc}
        .ltorg

@ ---- update(r0 = new raw sample) -> r0 = mean of the last 32 samples; also min / max / count ----
        .global update
        .thumb_func
update:
        push    {r4, r5, lr}
        ldr     r4, =BASE
        ldr     r1, [r4, #0x20]
        cmp     r1, #0
        beq     1f
        movs    r2, #0                  @ first sample: fill the ring with it, sum = 32 * sample
        str     r2, [r4, #0x20]
        str     r0, [r4, #0x24]         @ the two previous samples for the median
        str     r0, [r4, #0x28]
        movs    r2, #RING_N
        adds    r3, r4, #0
        adds    r3, #0x40
2:      str     r0, [r3]
        adds    r3, #4
        subs    r2, #1
        bne     2b
        lsls    r1, r0, #SHIFT
        str     r1, [r4, #0x04]
1:      ldr     r1, [r4, #0x24]         @ median of 3 (this sample and the two before): a single bad conversion
        ldr     r2, [r4, #0x28]         @ (seen at 640 Hz: ~4 per second, any size) never reaches the mean / min / max
        str     r1, [r4, #0x28]
        str     r0, [r4, #0x24]
        cmp     r0, r1
        ble     5f
        movs    r3, r0
        movs    r0, r1
        movs    r1, r3
5:      cmp     r1, r2
        ble     6f
        movs    r3, r1
        movs    r1, r2
        movs    r2, r3
6:      cmp     r0, r1
        ble     7f
        movs    r1, r0
7:      movs    r0, r1                  @ the median is the sample from here on
        ldr     r1, [r4, #0x00]         @ idx 0..31
        lsls    r2, r1, #2
        adds    r2, #0x40
        ldr     r3, [r4, r2]            @ oldest sample
        str     r0, [r4, r2]
        ldr     r5, [r4, #0x04]
        adds    r5, r5, r0
        subs    r5, r5, r3
        str     r5, [r4, #0x04]
        adds    r1, #1
        movs    r2, #RING_MASK
        ands    r1, r2
        str     r1, [r4, #0x00]
        ldr     r1, [r4, #0x08]         @ min (signed)
        cmp     r0, r1
        bge     3f
        str     r0, [r4, #0x08]
3:      ldr     r1, [r4, #0x0c]         @ max (signed)
        cmp     r0, r1
        ble     4f
        str     r0, [r4, #0x0c]
4:      ldr     r1, [r4, #0x10]
        adds    r1, #1
        str     r1, [r4, #0x10]
        asrs    r0, r5, #SHIFT
        pop     {r4, r5, pc}
        .ltorg

@ ---- hook 1: replaces 'cmp r3,#3 / bne error' (0x08004602) in the UART command handler.  r3 = request code (byte 1).
@      3 (the stock command) and 4, 5, 6 (new) are accepted: fall through to the normal reply path; anything else = the stock error path.
        .global hook1
        .thumb_func
hook1:
        subs    r3, #3
        cmp     r3, #3
        bhi     1f
        bx      lr
1:      ldr     r0, =0x080046b5
        bx      r0
        .ltorg

@ ---- hook 2: replaces 'bl 0x8004acc' (0x08004666) = 'value to send'.  [sp+1] = request code of the frame being answered.
@      3: the cached (mean) value as before   4: latch min / max / count, reset them, return the min   5: latched max   6: latched count
        .global hook2
        .thumb_func
hook2:
        mov     r1, sp
        ldrb    r1, [r1, #1]
        cmp     r1, #4
        beq     c4
        cmp     r1, #5
        beq     c5
        cmp     r1, #6
        beq     c6
        ldr     r3, =GETTER
        bx      r3                      @ stock getter, returns to the handler through lr
c4:     ldr     r2, =BASE
        ldr     r0, [r2, #0x08]
        str     r0, [r2, #0x14]
        ldr     r1, [r2, #0x0c]
        str     r1, [r2, #0x18]
        ldr     r1, [r2, #0x10]
        str     r1, [r2, #0x1c]
        ldr     r1, =0x7fffffff
        str     r1, [r2, #0x08]
        ldr     r1, =0x80000000
        str     r1, [r2, #0x0c]
        movs    r1, #0
        str     r1, [r2, #0x10]
        bx      lr
c5:     ldr     r2, =BASE
        ldr     r0, [r2, #0x18]
        bx      lr
c6:     ldr     r2, =BASE
        ldr     r0, [r2, #0x1c]
        bx      lr
        .ltorg
        .global endmark
endmark:
