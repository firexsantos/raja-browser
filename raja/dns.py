"""DNS-over-HTTPS (DNS terenkripsi) untuk seluruh mesin Chromium."""
from PySide6.QtWebEngineCore import QWebEngineGlobalSettings

PROVIDERS = {
    "system": ("DNS sistem (bawaan)", None),
    "cloudflare": ("Cloudflare (1.1.1.1)", "https://cloudflare-dns.com/dns-query"),
    "google": ("Google (8.8.8.8)", "https://dns.google/dns-query"),
    "quad9": ("Quad9 (memblokir situs berbahaya)", "https://dns.quad9.net/dns-query"),
    "adguard": ("AdGuard (memblokir iklan)", "https://dns.adguard-dns.com/dns-query"),
    "custom": ("Kustom…", None),
}


def apply_dns(config):
    """Terapkan pengaturan DNS. Mengembalikan teks status."""
    choice = config.get("privacy.dns", "system")
    G = QWebEngineGlobalSettings
    mode = G.DnsMode()
    if choice == "system":
        mode.secureMode = G.SecureDnsMode.SystemOnly
        mode.serverTemplates = []
    else:
        tpl = config.get("privacy.dns_custom", "").strip() if choice == "custom" else PROVIDERS.get(choice, (0, None))[1]
        if not tpl:
            mode.secureMode = G.SecureDnsMode.SystemOnly
            mode.serverTemplates = []
        else:
            mode.secureMode = G.SecureDnsMode.SecureWithFallback
            mode.serverTemplates = [tpl]
    try:
        ok = G.setDnsMode(mode)
    except Exception:
        ok = False
    return ok
