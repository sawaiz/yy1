MEMORY
{
    FLASH (rwx) : ORIGIN = 0x20000000, LENGTH = 32K     /* really RAM */
    RAM (rwx)  : ORIGIN = 0x20008000, LENGTH = 96K
}
ENTRY(reset_handler)
_estack = ORIGIN(RAM) + LENGTH(RAM);
SECTIONS
{
    .text : { KEEP(*(.vectors)) *(.text*) *(.rodata*) . = ALIGN(4); } > FLASH
    _sidata = LOADADDR(.data);
    .data : { _sdata = .; *(.data*) . = ALIGN(4); _edata = .; } > RAM AT > FLASH
    .bss (NOLOAD) : { _sbss = .; *(.bss*) *(COMMON) . = ALIGN(4); _ebss = .; } > RAM
    .noinit (NOLOAD) : { *(.noinit*) . = ALIGN(4); _enoinit = .; } > RAM
    ASSERT(_enoinit + 16K < _estack, "less than 16 KB left for the stack")
    /DISCARD/ : { *(.ARM.exidx*) *(.comment) }
}
