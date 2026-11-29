SECTIONS
{
  .text __image_base__ + __section_alignment__ :
  {
    *(.text*) *(.data*) *(.rdata*) *(.bss*) *(COMMON)
  }
  .edata BLOCK(__section_alignment__) : { *(.edata*) }
  .rsrc BLOCK(__section_alignment__) : { *(.rsrc*) }
  .reloc BLOCK(__section_alignment__) : { *(.reloc*) }
  /DISCARD/ : { *(.comment*) *(.note*) *(.drectve*) }
}
