# make        firmware for the YY1 main board, and the desktop build
# make host   desktop build only (used by the tests)
# There is no flash target on purpose: see README.md.

CORE  := src/main.c src/proto.c src/machine.c src/motion.c src/camera.c src/mailbox.c src/journal.c src/screen.c
HEAD  := $(wildcard src/*.h)
WARN  := -std=c11 -Wall -Wextra -Werror -Wshadow -Wconversion -Wno-sign-conversion
CROSS ?= arm-none-eabi-
ARM   := -mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=hard -ffreestanding -nostdlib \
         -Os -g -ffunction-sections -fdata-sections -Wdouble-promotion

all: build/yy1fw.bin build/yy1host
host: build/yy1host

build/yy1fw.elf: $(CORE) $(HEAD) stm32/hal_stm32.c stm32/stm32f407.ld
	@mkdir -p build
	$(CROSS)gcc $(WARN) $(ARM) $(CORE) stm32/hal_stm32.c -T stm32/stm32f407.ld -Wl,--gc-sections -lgcc -o $@
	$(CROSS)size $@

# The same image with QEMU's broken step timer replaced and commands on the serial port. Never flash this one.
build/yy1emu.elf: $(CORE) $(HEAD) stm32/hal_stm32.c stm32/stm32f407.ld
	@mkdir -p build
	$(CROSS)gcc $(WARN) $(ARM) -DEMULATOR -DSERIAL_HOST $(CORE) stm32/hal_stm32.c -T stm32/stm32f407.ld -Wl,--gc-sections -lgcc -o $@

# The same firmware, run from RAM through the debug pads, to try it on a board that keeps its own firmware. A power cycle undoes it.
build/yy1ram.elf: $(CORE) $(HEAD) stm32/hal_stm32.c stm32/stm32f407-ram.ld
	@mkdir -p build
	$(CROSS)gcc $(WARN) $(ARM) $(CORE) stm32/hal_stm32.c -T stm32/stm32f407-ram.ld -Wl,--gc-sections -lgcc -o $@

build/yy1ram.bin: build/yy1ram.elf
	$(CROSS)objcopy -O binary $< $@

build/yy1fw.bin: build/yy1fw.elf
	$(CROSS)objcopy -O binary $< $@

build/yy1host: $(CORE) $(HEAD) host/hal_host.c
	@mkdir -p build
	$(CC) $(WARN) -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all $(CORE) host/hal_host.c -o $@

clean:
	rm -rf build

.PHONY: all host clean
