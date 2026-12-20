# Integrado al final de config.sh. Sólo para el chroot de construcción de KIWI.
if [[ "$kiwi_profiles" == *"KDE-Desktop-Live"* ]]; then
    test -f /.kconfig
    test -f /usr/share/vespera/iso-en-construccion
    test "$(rpm --eval '%{fedora}')" = 45
    for command in python3 gdbus kwriteconfig6 plasma-apply-colorscheme plasma-apply-wallpaperimage; do
        command -v "$command"
    done
    test -f /usr/lib/systemd/system/plasmalogin.service
    systemctl enable --force plasmalogin.service
    test -x /usr/libexec/vespera-primer-inicio
    test -f /etc/skel/.config/vespera/primer-inicio.pendiente
    test -f /usr/share/plasma/look-and-feel/com.vespera.desktop/metadata.json
    test -f /usr/share/color-schemes/vespera-claro.colors
    test -f /usr/share/vespera/fondo.png
    test -f /usr/share/vespera/logo.png
    # KIWI genera el initramfs después; no regenerar los kernels del anfitrión.
    rm /usr/share/vespera/iso-en-construccion
fi
