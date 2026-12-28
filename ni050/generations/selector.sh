# Sourced by the isolated ARM64 init only. Fixed catalogue in the immutable
# initramfs. State is authenticated only against accidental/torn writes.
A='0:A:-:0'
PENDING='1:A:B:1'
SPENT='2:A:B:0'
B='3:B:-:0'
hash_file() {
    local text
    text=$(sha256sum "$1") || return 1
    echo "${text%% *}"
}
digest() {
    local text
    text=$(printf '%s\n' "$1" | sha256sum) || return 1
    echo "${text%% *}"
}
record() {
    local state=$1
    printf '%s %s\n' "$state" "$(digest "$state")"
}
read_state() {
    local val
    for file in /disk/meta.0 /disk/meta.1; do
        [ -f "$file" ] && [ ! -L "$file" ] || return 1
    done
    cmp -s /disk/meta.0 /disk/meta.1 || return 1
    for val in "$A" "$PENDING" "$SPENT" "$B"; do
        if record "$val" | cmp -s - /disk/meta.0; then
            echo "$val"
            return 0
        fi
    done
    return 1
}
write_one() {
    local tmp="/disk/meta.$1.new" path="/disk/meta.$1"
    record "$2" > "$tmp" && barrier "$tmp" && mv -f "$tmp" "$path" &&
        barrier /disk && record "$2" | cmp -s - "$path"
}
publish() {
    write_one 0 "$1" || return 1
    # A torn write or one old copy never recovers the trial budget.
    checkpoint "first-$1"
    write_one 1 "$1" && [ "$(read_state)" = "$1" ]
}
choose() {
    local state
    selected=Rescue
    trial=no
    state=$(read_state) || return 0
    case "$state" in
        "$A"|"$SPENT") selected=A ;;
        "$B") selected=B ;;
        "$PENDING")
            # Before any mount of the candidate or execution from its layer.
            publish "$SPENT" || return 0
            selected=B
            trial=yes
            ;;
    esac
}
validate_base() {
    local hash
    case "$1" in A) hash=$HASH_A ;; B) hash=$HASH_B ;; *) return 1 ;; esac
    [ -f "/disk/$1/root.sqfs" ] && [ ! -L "/disk/$1/root.sqfs" ] &&
        [ "$(hash_file "/disk/$1/root.sqfs")" = "$hash" ]
}
mount_root() {
    local slot=$1 dir="/disk/$1"
    validate_base "$slot" || return 1
    for path in "$dir" "$dir/upper" "$dir/work"; do
        [ -d "$path" ] && [ ! -L "$path" ] || return 1
    done
    losetup -r /dev/loop0 "$dir/root.sqfs" || return 1
    mount -t squashfs -o ro,nodev,nosuid /dev/loop0 /lower || return 1
    mount -t overlay -o "nodev,nosuid,lowerdir=/lower,upperdir=$dir/upper,workdir=$dir/work" overlay /merged || return 1
    [ "$(cat /merged/etc/nura-base)" = "$slot" ] || return 1
    chroot /merged /usr/bin/busybox test -f /etc/nura-base
}
close_root() {
    if grep -q ' /merged ' /proc/mounts; then umount /merged || return 1; fi
    if grep -q ' /lower ' /proc/mounts; then umount /lower || return 1; fi
    if losetup /dev/loop0 >/dev/null 2>&1; then losetup -d /dev/loop0 || return 1; fi
    return 0
}
boot() {
    choose
    [ "$selected" != Rescue ] || return 0
    if mount_root "$selected"; then return 0; fi
    close_root || die unmount
    selected=Rescue
    # The only authorized automatic fallback is to the still confirmed A
    # before B is committed. Do not assume backwards compatibility later.
    if [ "$trial" = yes ] && mount_root A; then
        selected=A
        trial=no
    fi
}
commit() {
    [ "$selected" = B ] && [ "$trial" = yes ] && [ "$(read_state)" = "$SPENT" ] &&
        smoke && barrier /merged && publish "$B"
}
prepare() {
    # Test adapter for a pre-verified systemd-sysupdate regular-file transfer.
    # Invoked only on an explicit update request, never from ordinary boot.
    [ "$selected" = A ] && [ "$trial" = no ] && [ "$(read_state)" = "$A" ] || return 1
    local source=/disk/installed/nura_2.sqfs dir=/disk/B
    [ "$(hash_file "$source")" = "$HASH_B" ] || return 1
    [ "$(df -k /disk | awk 'END {print $4}')" -ge 8192 ] || return 1
    [ ! -e "$dir" ] && [ ! -L "$dir" ] || return 1
    mkdir "$dir" "$dir/upper" "$dir/work" || return 1
    cp "$source" "$dir/root.part" && barrier "$dir/root.part" || return 1
    checkpoint part
    mv "$dir/root.part" "$dir/root.sqfs" && barrier "$dir" && validate_base B || return 1
    # Copy only the whitelisted configuration. Never share apk's database.
    [ "$(cat /merged/etc/nura-settings)" = 'schema=1 theme=dark' ] || return 1
    mkdir "$dir/upper/etc" || return 1
    echo 'schema=2 theme=dark' > "$dir/upper/etc/nura-settings" || return 1
    barrier "$dir/upper/etc/nura-settings" && barrier "$dir/upper/etc" &&
        barrier "$dir/upper" && barrier "$dir" && barrier /disk || return 1
    checkpoint staged
    publish "$PENDING"
}
