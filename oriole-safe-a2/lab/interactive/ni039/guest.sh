grep -qw fuse /proc/filesystems
test -c /dev/fuse
systemctl is-active ni039-filter.service
nft list table inet nura39 | grep 'policy drop'
echo FILTER39_OK
for i in {1..50};do test -s /run/ni039/2 && break; sleep .4; done
for i in 0 1 2;do test -s "/run/ni039/$i";done
echo SNAPSHOT39_OK
lab systemctl --user start xdg-document-portal.service || :
for i in {1..40};do
 grep -q ' /run/user/10000/doc .*fuse.portal' /proc/mounts && break
 sleep .25
done
if grep -q ' /run/user/10000/doc .*fuse.portal' /proc/mounts;then
 echo PORTAL39_MOUNTED
else
 lab systemctl --user status xdg-document-portal.service || :
 grep fuse /proc/mounts || :
 echo PORTAL39_UNKNOWN
fi
