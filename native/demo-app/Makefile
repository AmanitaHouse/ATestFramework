# Consumer-style micro-app — ApolloCrossDev, no upload.
HERE := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
APOLLOCROSSDEV ?= /home/ami/ApolloCrossDev
GCC_FLAVOR ?= GCC-6.50-Stable
PREFIX ?= $(APOLLOCROSSDEV)/Compilers/$(GCC_FLAVOR)
CC := $(PREFIX)/bin/m68k-amigaos-gcc

CFLAGS := -noixemul -O2 -m68020 -fomit-frame-pointer -std=gnu99 -Wall -Werror
INCLUDES := -I$(PREFIX)/m68k-amigaos/libnix/include \
	-I$(PREFIX)/m68k-amigaos/sys-include \
	-I$(PREFIX)/m68k-amigaos/ndk-include

OUT := $(HERE)/out/demo_app

.PHONY: all clean compile

all: compile

compile: $(OUT)

$(HERE)/out:
	mkdir -p $(HERE)/out

$(OUT): demo_app.c | $(HERE)/out
	$(CC) $(CFLAGS) $(INCLUDES) -o $@ $<

clean:
	rm -f $(OUT)
