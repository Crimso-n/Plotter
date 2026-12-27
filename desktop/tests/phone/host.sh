#!/system/bin/sh
# host.sh: tells a simulated phone that it has a USB socket for other devices, and starts Android again. Needed once after each start of the phone
setenforce 0
rm -rf /data/local/tmp/perm; mkdir /data/local/tmp/perm; cp -r /vendor/etc/permissions/. /data/local/tmp/perm/
echo '<permissions><feature name="android.hardware.usb.host" /></permissions>' > /data/local/tmp/perm/android.hardware.usb.host.xml
chmod 755 /data/local/tmp/perm; chmod 644 /data/local/tmp/perm/*
mount -o bind /data/local/tmp/perm /vendor/etc/permissions
stop; sleep 3; setprop sys.boot_completed 0; start
