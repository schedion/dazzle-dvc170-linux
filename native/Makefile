CFLAGS = -O2 -fPIC -Iinclude -I. -Wno-unused-function -Wno-implicit-fallthrough
UNAME_S := $(shell uname -s)
ifeq ($(UNAME_S),Darwin)
LIB := ../dazzle/libdazzle.dylib
LDFLAGS := -dynamiclib
else
LIB := ../dazzle/libdazzle.so
LDFLAGS := -shared
endif

$(LIB): go7007-fw.c dazzle_native.c go7007-priv.h include/kshim.h
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ go7007-fw.c dazzle_native.c

all: $(LIB)

.PHONY: all
