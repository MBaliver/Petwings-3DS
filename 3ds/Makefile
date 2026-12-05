#---------------------------------------------------------------------------------
.SUFFIXES:
#---------------------------------------------------------------------------------

ifeq ($(strip $(DEVKITARM)),)
$(error "Please set DEVKITARM in your environment. export DEVKITARM=<path to>devkitARM")
endif

TOPDIR ?= $(CURDIR)
include $(DEVKITARM)/3ds_rules

TARGET		:= PetWings-3DS
BUILD		:= build
SOURCES		:= source ../src ../third_party
DATA		:= 
INCLUDES	:= source ../src ../third_party
ROMFS		:= ../data

APP_TITLE	:= PetWings
APP_DESCRIPTION	:= PetWings for Nintendo 3DS
APP_AUTHOR	:= Saito Games / Port
APP_VERSION_MAJOR := 1
APP_VERSION_MINOR := 3
APP_VERSION_MICRO := 3
# CIA title version = major << 10 | minor << 4 | micro (1.3.3 = 1075). The HOME Menu caches the
# icon and banner per title version: bump the version whenever they change.
APP_TITLE_VERSION := 1075

ICON		:= meta/icon.png
BANNER_ART	:= -i meta/banner.png -a meta/banner.wav
BANNER_ICON	:= meta/icon.png

#---------------------------------------------------------------------------------
# Options for code generation
#---------------------------------------------------------------------------------
ARCH	:= -march=armv6k -mtune=mpcore -mfloat-abi=hard -mtp=soft

CFLAGS	:= -g -Wall -O3 -mword-relocations \
	   -ffunction-sections \
	   $(ARCH)

CFLAGS	+= $(INCLUDE) -D__3DS__

CXXFLAGS := $(CFLAGS) -fno-rtti -fno-exceptions -std=gnu++17

ASFLAGS	:= -g $(ARCH)

LDFLAGS	:= -specs=3dsx.specs -g $(ARCH) -Wl,-Map,$(notdir $*.map)

LIBS	:= -lcitro2d -lcitro3d -lctru -lm

LIBDIRS	:= $(CTRULIB) $(PORTLIBS)

#---------------------------------------------------------------------------------
ifneq ($(BUILD),$(notdir $(CURDIR)))
#---------------------------------------------------------------------------------

export OUTPUT	:= $(CURDIR)/$(TARGET)
export TOPDIR	:= $(CURDIR)

export VPATH	:= $(foreach dir,$(SOURCES),$(CURDIR)/$(dir)) \
		   $(foreach dir,$(DATA),$(CURDIR)/$(dir))

export DEPSDIR	:= $(CURDIR)/$(BUILD)

CFILES		:= $(foreach dir,$(SOURCES),$(notdir $(wildcard $(dir)/*.c)))
# Exclude the other platforms
CPPFILES	:= $(filter-out platform_sdl.cpp platform_miyoo.cpp,$(foreach dir,$(SOURCES),$(notdir $(wildcard $(dir)/*.cpp))))
SFILES		:= $(foreach dir,$(SOURCES),$(notdir $(wildcard $(dir)/*.s)))

export LD	:= $(CXX)

export OFILES_SOURCES := $(CPPFILES:.cpp=.o) $(CFILES:.c=.o) $(SFILES:.s=.o)
export OFILES := $(OFILES_SOURCES) ui.t3x.o

export INCLUDE	:= $(foreach dir,$(INCLUDES),-I$(CURDIR)/$(dir)) \
		   $(foreach dir,$(LIBDIRS),-I$(dir)/include) \
		   -I$(CURDIR)/$(BUILD)

export LIBPATHS	:= $(foreach dir,$(LIBDIRS),-L$(dir)/lib)

export _3DSXDEPS := $(OUTPUT).smdh
export APP_ICON  := $(TOPDIR)/$(ICON)
export _3DSXFLAGS += --smdh=$(CURDIR)/$(TARGET).smdh --romfs=$(CURDIR)/$(ROMFS)

MAKEROM		:= $(TOPDIR)/../tools/3ds-bin/makerom
BANNERTOOL	:= $(TOPDIR)/../tools/3ds-bin/bannertool

.PHONY: all clean cia

all: $(BUILD) $(DEPSDIR)
	@$(MAKE) --no-print-directory -C "$(BUILD)" -f "$(CURDIR)/Makefile"

$(BUILD):
	@mkdir -p "$@"

ifneq ($(DEPSDIR),$(BUILD))
$(DEPSDIR):
	@mkdir -p "$@"
endif

cia: all
	@"$(BANNERTOOL)" makebanner $(BANNER_ART) -o meta/banner.bnr
	@"$(BANNERTOOL)" makesmdh -s "$(APP_TITLE)" -l "$(APP_DESCRIPTION)" -p "$(APP_AUTHOR)" -i $(BANNER_ICON) -o meta/icon.icn
	@"$(MAKEROM)" -f cia -o "$(TARGET).cia" -DAPP_ENCRYPTED=false -target t \
		-ver $(APP_TITLE_VERSION) -elf "$(OUTPUT).elf" -icon meta/icon.icn -banner meta/banner.bnr \
		-rsf meta/app.rsf
	@echo "Built $(TARGET).cia successfully!"

clean:
	@echo "Cleaning..."
	@rm -rf "$(BUILD)" "$(TARGET).3dsx" "$(TARGET).smdh" "$(TARGET).elf" "$(TARGET).cia" meta/banner.bnr meta/icon.icn

#---------------------------------------------------------------------------------
else
#---------------------------------------------------------------------------------

$(OUTPUT).3dsx	: $(OUTPUT).elf $(_3DSXDEPS)

$(OUTPUT).elf	: $(OFILES)

# Bottom-screen UI atlas, made from the game's bitmaps (data/gfx) on every build
UI_SRC := $(TOPDIR)/../tools/make_3ds_assets.py $(TOPDIR)/../tools/prepare_data.py $(wildcard $(TOPDIR)/../data/gfx/*.bmp)
ui.t3x ui.h &: $(UI_SRC)
	@echo ui.t3x
	@python3 $(TOPDIR)/../tools/make_3ds_assets.py ui $(TOPDIR)/../data uigfx
	@tex3ds -i uigfx/ui.t3s -H ui.h -o ui.t3x

ui.t3x.o ui_t3x.h &: ui.t3x
	@$(bin2o)

$(OFILES_SOURCES) : ui.h ui_t3x.h

-include $(DEPSDIR)/*.d

#---------------------------------------------------------------------------------
endif
#---------------------------------------------------------------------------------
