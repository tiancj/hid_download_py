# encoding: utf8
#
# HID Download Tool
#
# Copyright (c) BekenCorp. (chunjian.tian@bekencorp.com).  All rights reserved.
#
# This software may be distributed under the terms of the BSD license.
# See README for more details.
#
# Ported from spi_download_tool_sz/hid_download_tool/src/Chip/BK7236NControl.cpp

import time
import struct
from .ExternDownloadFormat import CHIP_EXTERN_Reset, CHIP_EXTERN_End
from .BK3435DownloadFormat import CHIP_BK3435_Start, ChangeInterface
from ..hid_commands import (
    RESET_ENABLE_PIN,
    WRITE_COMMAND_CMD,
    READ_COMMAND_CMD,
    WRITE_FLASH_CMD,
    READ_AHB_REG,
    HARD_SPI,
)

FT_MSG_SIZE_FLASH = 0x40


def WriteCmdOpera(hidDev, cmd, payload, length):
    send_buf = bytearray(FT_MSG_SIZE_FLASH)
    send_buf[0] = WRITE_FLASH_CMD
    send_buf[1] = cmd & 0xFF

    addr_en = False
    if length - 3 >= 0:
        send_buf[2:2+length] = payload[0:length]
        send_buf[5] = 2
        length -= 3
        addr_en = True

    if length > 0:
        offset = 3 if addr_en else 0
        send_buf[7:7+length] = payload[offset:offset+length]
        send_buf[6] = length

    hidDev.WriteHid(send_buf)


def write_debug_ahb_reg(hidDev, cmd, addr, value):
    send_buf = bytearray(FT_MSG_SIZE_FLASH)
    send_buf[0] = WRITE_FLASH_CMD
    send_buf[1] = cmd & 0xFF
    send_buf[5] = 0
    send_buf[6] = 8
    send_buf[7:11] = struct.pack('<I', addr)
    send_buf[11:15] = struct.pack('<I', value)
    hidDev.WriteHid(send_buf)


def CHIP_BK7236N_Reset(hid_downloader, spi_mode, DownFormat):
    hidDev = hid_downloader.dev
    if spi_mode == HARD_SPI:
        ChangeInterface(hidDev, DownFormat)

    send_buf = bytearray(FT_MSG_SIZE_FLASH)
    send_buf[0] = RESET_ENABLE_PIN
    hidDev.WriteHid(send_buf)

    enter_download = False
    for _ in range(500):
        send_buf = bytearray(FT_MSG_SIZE_FLASH)
        send_buf[0] = WRITE_COMMAND_CMD
        send_buf[1] = 0xC5
        hidDev.WriteHid(send_buf)

        send_buf = bytearray(FT_MSG_SIZE_FLASH)
        send_buf[0] = READ_COMMAND_CMD
        hidDev.WriteHid(send_buf)

        out_buf = hidDev.ReadHid(FT_MSG_SIZE_FLASH)
        if out_buf and out_buf[0] == 0x5C:
            enter_download = True
            break

    if not enter_download:
        return False

    # 56 00 20
    WriteCmdOpera(hidDev, 0x56, [0x00, 0x20], 2)
    # close wdt
    write_debug_ahb_reg(hidDev, 0xE6, 0x44800010, 0x005A0000)
    write_debug_ahb_reg(hidDev, 0xE6, 0x44800010, 0x00A50000)
    # enter download mode
    WriteCmdOpera(hidDev, 0x56, [0x00, 0x10], 2)

    if spi_mode == HARD_SPI:
        hid_downloader.SetVccVppLoadStatu()
    time.sleep(0.1)

    return CHIP_EXTERN_Reset(hid_downloader)


def CHIP_BK7236N_End(hid_downloader):
    return CHIP_EXTERN_End(hid_downloader)


def CHIP_BK7236N_DebugDl_Reset(hid_downloader, spi_mode, DownFormat):
    """芯片调试下载使用的复位: 只发送 0x56 00 10 进入下载模式, 不走 C5/WDT 全流程"""
    hidDev = hid_downloader.dev
    if spi_mode == HARD_SPI:
        ChangeInterface(hidDev, DownFormat)

    # enter download mode
    WriteCmdOpera(hidDev, 0x56, [0x00, 0x10], 2)
    if spi_mode == HARD_SPI:
        hid_downloader.SetVccVppLoadStatu()
    time.sleep(0.1)

    return CHIP_EXTERN_Reset(hid_downloader)


def CHIP_BK7236N_ModeWrite(hid_downloader, cmd=0xC5):
    """模式写: 使能复位脚并轮询 cmd 直到返回 0x5C, 然后进入下载模式"""
    hidDev = hid_downloader.dev
    send_buf = bytearray(FT_MSG_SIZE_FLASH)
    send_buf[0] = RESET_ENABLE_PIN
    hidDev.WriteHid(send_buf)

    for _ in range(500):
        send_buf = bytearray(FT_MSG_SIZE_FLASH)
        send_buf[0] = WRITE_COMMAND_CMD
        send_buf[1] = cmd & 0xFF
        hidDev.WriteHid(send_buf)

        send_buf = bytearray(FT_MSG_SIZE_FLASH)
        send_buf[0] = READ_COMMAND_CMD
        hidDev.WriteHid(send_buf)

        out_buf = hidDev.ReadHid(FT_MSG_SIZE_FLASH)
        if out_buf and out_buf[0] == 0x5C:
            break

    time.sleep(0.1)
    # 56 00 20
    WriteCmdOpera(hidDev, 0x56, [0x00, 0x20], 2)
    # close wdt
    write_debug_ahb_reg(hidDev, 0xE6, 0x44800010, 0x005A0000)
    write_debug_ahb_reg(hidDev, 0xE6, 0x44800010, 0x00A50000)
    return True


def CHIP_BK7236N_ExtraWrite(hid_downloader, cmd, addr, data):
    """其它写: WRITE_FLASH_CMD + cmd + [addr, data]"""
    WriteCmdOpera(hid_downloader.dev, cmd, [addr & 0xFF, data & 0xFF], 2)
    return True


def read_debug_ahb_reg(hidDev, cmd, addr):
    send_buf = bytearray(FT_MSG_SIZE_FLASH)
    send_buf[0] = READ_AHB_REG
    send_buf[1] = cmd & 0xFF
    send_buf[5] = 4
    send_buf[6] = 4
    send_buf[2:6] = struct.pack('>I', addr & 0xFFFFFFFF)
    hidDev.WriteHid(send_buf)

    out_buf = hidDev.ReadHid(FT_MSG_SIZE_FLASH)
    if not out_buf or len(out_buf) < 4:
        return None
    return int.from_bytes(bytes(out_buf[:4]), 'big')


def CHIP_BK7236N_RegWrite(hid_downloader, addr, value, safety=False):
    """寄存器写: cmd 默认 0xA6, safety 时用 0xE6"""
    cmd = 0xE6 if safety else 0xA6
    write_debug_ahb_reg(hid_downloader.dev, cmd, addr & 0xFFFFFFFF, value & 0xFFFFFFFF)
    return True


def CHIP_BK7236N_RegRead(hid_downloader, addr, safety=False):
    """寄存器读: cmd 默认 0xA9, safety 时用 0xE9, 失败返回 None"""
    cmd = 0xE9 if safety else 0xA9
    return read_debug_ahb_reg(hid_downloader.dev, cmd, addr & 0xFFFFFFFF)


def CHIP_BK7236N_FastStart(hid_downloader):
    """FastStart: 快速进入下载模式"""
    hidDev = hid_downloader.dev
    entered = False
    for _ in range(10):
        send_buf = bytearray(FT_MSG_SIZE_FLASH)
        send_buf[0] = RESET_ENABLE_PIN
        hidDev.WriteHid(send_buf)

        for _ in range(500):
            send_buf = bytearray(FT_MSG_SIZE_FLASH)
            send_buf[0] = WRITE_COMMAND_CMD
            send_buf[1] = 0xC5
            hidDev.WriteHid(send_buf)

            send_buf = bytearray(FT_MSG_SIZE_FLASH)
            send_buf[0] = READ_COMMAND_CMD
            hidDev.WriteHid(send_buf)

            out_buf = hidDev.ReadHid(FT_MSG_SIZE_FLASH)
            if out_buf and out_buf[0] == 0x5C:
                entered = True
                break
        if entered:
            break

    if not entered:
        return False

    # 56 00 20
    WriteCmdOpera(hidDev, 0x56, [0x00, 0x20], 2)
    write_debug_ahb_reg(hidDev, 0xE6, 0x44010008, 0x00001000)
    # 56 01 10
    WriteCmdOpera(hidDev, 0x56, [0x01, 0x10], 2)

    for value in (0x02000002, 0x02000000, 0x02000002, 0x02000000, 0x00000000):
        write_debug_ahb_reg(hidDev, 0xE6, 0x44040174, value)
    return True

