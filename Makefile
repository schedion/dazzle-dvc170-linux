.PHONY: all clean install

all:
	$(MAKE) -C native

clean:
	rm -f dazzle/libdazzle.so dazzle/libdazzle.dylib

install:
	sudo ./scripts/install.sh
