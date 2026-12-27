#!/system/bin/sh
# plug.sh setup PORT | in | out: the pretend plotter's cable, inside a simulated phone. PORT: of pc.py on the PC
G=/config/usb_gadget/g1
case $1 in
setup)
    setprop sys.usb.configfs 0; sleep 1             # so that init doesn't put adb's part back
    echo "" > $G/UDC; sleep 1
    [ -e $G/functions/ffs.plotter ] || mkdir $G/functions/ffs.plotter
    mkdir -p /dev/usb-ffs/plotter; [ -e $G/configs/b.1 ] || mkdir $G/configs/b.1
    mount | grep -q usb-ffs/plotter || mount -t functionfs plotter /dev/usb-ffs/plotter
    echo 0x0483 > $G/idVendor; echo 0x5740 > $G/idProduct; echo 2 > $G/bDeviceClass; echo 0x0200 > $G/bcdUSB
    [ -e $G/strings/0x409 ] || mkdir $G/strings/0x409
    echo STMicroelectronics > $G/strings/0x409/manufacturer; echo "MARLIN_STM32G0B1RE CDC" > $G/strings/0x409/product; echo 123 > $G/strings/0x409/serialnumber
    pidof board || (setsid nohup /data/local/tmp/board $2 > /data/local/tmp/board.log 2>&1 < /dev/null &)
    sleep 2; rm $G/configs/b.1/f1; ln -s $G/functions/ffs.plotter $G/configs/b.1/f1 ;;
in) echo 0x0483 > $G/idVendor; echo 0x5740 > $G/idProduct; echo 2 > $G/bDeviceClass; echo dummy_udc.0 > $G/UDC ;;
out) echo "" > $G/UDC ;;
esac
echo "the cable is ${1/setup/out}"
