#!/usr/bin/env python3
# encoding: utf8
#
# HID Download Tool
#
# Copyright (c) BekenCorp. (chunjian.tian@bekencorp.com).  All rights reserved.
#
# This software may be distributed under the terms of the BSD license.
# See README for more details.

import sys
import os
import argparse
import threading

import bkutil
import hid

chip_map = {
    "bk7231": bkutil.CHIP_TYPE_BK7231,
    "bk7231s": bkutil.CHIP_TYPE_BK7231U,
    "bk7231u": bkutil.CHIP_TYPE_BK7231U,
    "bk7231n": bkutil.CHIP_TYPE_BK7231U,
    "bk7221u": bkutil.CHIP_TYPE_BK7221U,
    "bk7251": bkutil.CHIP_TYPE_BK7251,
    "bk7236n": bkutil.CHIP_TYPE_BK7236N,
}

DEBUG_ACTIONS = ['enter', 'faststart', 'mode', 'extra', 'regrd', 'regwr', 'download']


def parse_args():
    description = '''Beken HID Downloader.'''
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('-c', '--chip',
                        default='bk7231u',
                        choices=chip_map.keys(),
                        help="chip type, defaults to bk7231u")
    parser.add_argument('-m', '--mode',
                        choices=['soft', 'hard'],
                        default='hard',
                        help="SPI mode, defaults to hardware mode")
    parser.add_argument('-d', '--debug', metavar='ACTION',
                        choices=DEBUG_ACTIONS,
                        help="enter BK7236N debug mode then run ACTION: "
                             "enter, faststart, mode, extra, regrd, regwr, download")
    parser.add_argument('-a', '--addr', type=lambda x: int(x, 16),
                        help="address for debug action, e.g. 0x44000100")
    parser.add_argument('-v', '--value', type=lambda x: int(x, 16),
                        help="value for debug action, e.g. 0x1")
    parser.add_argument('--cmd', type=lambda x: int(x, 16),
                        help="command for debug mode/extra action")
    parser.add_argument('--data', type=lambda x: int(x, 16),
                        help="data byte for debug extra action")
    parser.add_argument('--safety', action='store_true',
                        help="use safe AHB register command (0xE6/0xE9)")
    parser.add_argument('-f', '--file',
                        help="image file for debug download action")
    parser.add_argument('filename', nargs='?',
                        help='specify file_crc.bin')
    args = parser.parse_args()

    return args


def find_spi_devices():
    spi_device_paths = []
    for device in hid.enumerate():
        if device['vendor_id'] == 0x10c4 and device["product_id"] == 0x0033:
            spi_device_paths.append(device['path'])
    return spi_device_paths


def check_debug_args(args):
    if args.debug == 'extra' and (args.cmd is None or args.addr is None or args.data is None):
        print("extra action requires --cmd, --addr and --data")
        sys.exit(-1)
    if args.debug == 'regwr' and (args.addr is None or args.value is None):
        print("regwr action requires --addr and --value")
        sys.exit(-1)
    if args.debug == 'regrd' and args.addr is None:
        print("regrd action requires --addr")
        sys.exit(-1)
    if args.debug == 'download':
        filename = args.file or args.filename
        if not filename:
            print("download action requires -f/--file")
            sys.exit(-1)
        if not os.path.exists(filename):
            print("file: {} not exist".format(filename))
            sys.exit(-1)
    if args.debug == 'faststart':
        filename = args.file or args.filename
        if filename and not os.path.exists(filename):
            print("file: {} not exist".format(filename))
            sys.exit(-1)


def run_debug(args):
    if args.chip != 'bk7236n':
        print("debug mode only supported for bk7236n")
        sys.exit(-1)

    check_debug_args(args)

    spi_device_paths = find_spi_devices()
    if not spi_device_paths:
        print("No SPI hardward dectected")
        sys.exit(-1)

    spi_mode = 2 if args.mode == 'soft' else 0
    downloader = bkutil.HidDownloader(chip_map[args.chip], spi_mode,
                                      path=spi_device_paths[0])

    action = args.debug
    target = args.file or args.filename

    # faststart with an image: flash it first, then enter debug and faststart
    if action == 'faststart' and target:
        if not downloader.Download(target):
            print("烧录失败")
            sys.exit(-1)
        downloader.CloseDevice()

    try:
        if not downloader.EnterDebug():
            print("进入调试模式失败")
            sys.exit(-1)
    except OSError:
        print("打开SPI失败")
        sys.exit(-1)

    if action == 'faststart':
        ok = bkutil.CHIP_BK7236N_FastStart(downloader)
    elif action == 'mode':
        cmd = 0xC5 if args.cmd is None else args.cmd
        ok = bkutil.CHIP_BK7236N_ModeWrite(downloader, cmd)
    elif action == 'extra':
        ok = bkutil.CHIP_BK7236N_ExtraWrite(downloader, args.cmd, args.addr, args.data)
    elif action == 'regwr':
        ok = bkutil.CHIP_BK7236N_RegWrite(downloader, args.addr, args.value, args.safety)
    elif action == 'regrd':
        value = bkutil.CHIP_BK7236N_RegRead(downloader, args.addr, args.safety)
        ok = value is not None
        if ok:
            print("0x{:08X} = 0x{:08X}".format(args.addr, value))
    elif action == 'download':
        ok = downloader.DebugDownload(args.file or args.filename)
    else:
        ok = True

    print("调试成功" if ok else "调试失败")
    sys.exit(0 if ok else -1)


# list all chips this tool supports
def show_all_chips():
    print("Available:")
    for c in chip_map.keys():
        print("\t{}".format(c))
    sys.exit(-1)


def main():
    args = parse_args()
    if args.debug:
        run_debug(args)
        return

    filename = args.filename
    chip_type = args.chip
    if not filename:
        print("filename must be specified, use -h for help")
        sys.exit(-1)
    if chip_type not in chip_map:
        print("Cannot find chip: {}".format(chip_type))
        show_all_chips()
    if not os.path.exists(filename):
        print("file: {} not exist".format(filename))
        sys.exit(-1)

    spi_mode = 2 if args.mode == 'soft' else 0

    # Detect SPI Hardware
    spi_device_paths = find_spi_devices()

    if not spi_device_paths:
        print("No SPI hardward dectected")
        sys.exit(-1)

    # run hid in seperate thread
    def hid_download_thread(index, path):
        downloader = bkutil.HidDownloader(chip_map[chip_type], spi_mode, path=path, extra=index)
        downloader.Download(filename)

    threads = []
    for index, path in enumerate(spi_device_paths):
        t = threading.Thread(target=hid_download_thread, args=(index, path))
        t.daemon = True
        t.start()
        threads.append(t)

    # Wait for all threads to terminate
    for t in threads:
        t.join()


if __name__ == '__main__':
    main()
