# Standalone ScrollRaster reproducer — ApolloCrossDev, no upload.
HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
APOLLOCROSSDEV ?= /home/ami/ApolloCrossDev
GCC_FLAVOR ?= GCC-6.50-Stable
PREFIX ?= $(APOLLOCROSSDEV)/Compilers/$(GCC_FLAVOR)
CC := $(PREFIX)/bin/m68k-amigaos-gcc
CPU_FLAG ?= -m68080

CFLAGS := -noixemul -O2 $(CPU_FLAG) -fomit-frame-pointer -std=gnu99 -Wall -Werror
INCLUDES := -I$(HERE) \
	-I$(PREFIX)/m68k-amigaos/libnix/include \
	-I$(PREFIX)/m68k-amigaos/sys-include \
	-I$(PREFIX)/m68k-amigaos/ndk-include

OUT_V4 := $(HERE)/out/scrollraster_repro
OUT_REF := $(HERE)/out/scrollraster_repro_68020

.PHONY: all clean compile

all: compile

compile: $(OUT_V4) $(OUT_REF)

$(HERE)/out:
	mkdir -p $(HERE)/out

$(OUT_V4): scrollraster_repro.c | $(HERE)/out
	$(CC) $(CFLAGS) $(INCLUDES) -o $@ $<

# 68020 binary for disposable AmigaOS 3.1 A4000 reference (same source/oracle).
$(OUT_REF): scrollraster_repro.c | $(HERE)/out
	$(CC) -noixemul -O2 -m68020 -fomit-frame-pointer -std=gnu99 -Wall -Werror \
		$(INCLUDES) -o $@ $<

clean:
	rm -f $(OUT_V4) $(OUT_REF)
