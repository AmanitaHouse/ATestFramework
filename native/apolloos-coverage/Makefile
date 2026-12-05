# ApolloOS native behavioural coverage — ApolloCrossDev build (no upload).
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

SRCS := common.c batch_exec.c batch_dos.c batch_intuition.c \
	batch_graphics.c batch_workbench.c batch_timer.c batch_asyncio.c \
	batch_arexx.c batch_apps.c main.c
OBJS := $(SRCS:.c=.o)
OUT := $(HERE)/out/atest_apolloos_cov

.PHONY: all clean compile

all: compile

compile: $(OUT)

$(HERE)/out:
	mkdir -p $(HERE)/out

$(OUT): $(OBJS) | $(HERE)/out
	$(CC) $(CFLAGS) $(INCLUDES) -o $@ $(OBJS)

%.o: %.c common.h
	$(CC) $(CFLAGS) $(INCLUDES) -c -o $@ $<

clean:
	rm -f $(OBJS) $(OUT)
