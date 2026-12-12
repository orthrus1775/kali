#!/usr/bin/env python3
"""Generate and enable an Apache or nginx vhost that fronts a local C2 handler.

Installs the given --cert/--key into the backend's conventional per-domain
SSL store (/etc/apache2/ssl/<domain>/ or /etc/nginx/ssl/<domain>/) and points
the vhost at that copy.

Run on the target host as root, e.g.:
    create-vhost.py example.com --backend nginx --cert /var/www/html/example.com.crt --key /var/www/html/example.com.key
    create-vhost.py example.com --backend apache --cert /var/www/html/example.com.crt --key /var/www/html/example.com.key
"""
import argparse
import os
import pathlib
import shutil
import subprocess
import sys

APACHE_SSL_STORE = "/etc/apache2/ssl"
NGINX_SSL_STORE = "/etc/nginx/ssl"

APACHE_TEMPLATE = """<VirtualHost *:80>
    ServerName {domain}
    ServerAlias www.{domain}
    DocumentRoot /var/www/{domain}/html

    RewriteEngine on
    RewriteCond %{{HTTP_USER_AGENT}} curl|wget [NC]
    RewriteRule ^a$ {redirect_url} [R,L]
    RewriteCond /var/www/{domain}/html%{{REQUEST_URI}} -f
    RewriteRule ^.*$ %{{REQUEST_FILENAME}} [L]
    RewriteRule ^.*$ https://127.0.0.1:{handler_port}%{{REQUEST_URI}} [P]
</VirtualHost>

<VirtualHost *:443>
    ServerName {domain}
    ServerAlias www.{domain}
    DocumentRoot /var/www/{domain}/html
    SSLEngine on
    SSLProxyEngine on
    SSLProxyVerify none
    SSLProxyCheckPeerCN off
    SSLProxyCheckPeerName off
    SSLProxyCheckPeerExpire off
    SSLCertificateFile {cert}
    SSLCertificateKeyFile {key}

    RewriteEngine on
    RewriteCond %{{HTTP_USER_AGENT}} curl|wget [NC]
    RewriteRule ^a$ {redirect_url} [R,L]
    RewriteCond /var/www/{domain}/html%{{REQUEST_URI}} -f
    RewriteRule ^.*$ %{{REQUEST_FILENAME}} [L]
    RewriteRule ^.*$ https://127.0.0.1:{handler_port}%{{REQUEST_URI}} [P]
</VirtualHost>
"""

NGINX_TEMPLATE = """server {{
    listen 80;
    server_name {domain} www.{domain};
    return 301 https://$host$request_uri;
}}

server {{
    listen 443 ssl{default_server};
    server_name {domain} www.{domain};

    ssl_certificate     {cert};
    ssl_certificate_key {key};
    ssl_protocols       TLSv1.2 TLSv1.3;

    client_header_buffer_size 32k;
    large_client_header_buffers 4 64k;
    gzip off;

    # After update-ca-certificates, swap verify off for:
    # proxy_ssl_verify on;
    # proxy_ssl_trusted_certificate /usr/local/share/ca-certificates/localhost.crt;
    # proxy_ssl_name localhost;

    location ~* ^/__utm\\.gif$ {{
        if ($request_method !~* GET) {{
            return 302 {redirect_url};
        }}
        if ($query_string !~ "^utmac=UA-2202604-2&utmcn=1&utmcs=ISO-8859-1&utmsr=1280x1024&utmsc=32-bit&utmul=en-US&utmcc=__utma.+$") {{
            return 302 {redirect_url};
        }}
        proxy_pass              https://127.0.0.1:{handler_port};
        proxy_redirect          off;
        proxy_ssl_verify        off;
        proxy_ssl_server_name   on;
        proxy_http_version      1.1;
        proxy_set_header        Connection "";
        include                 proxy_params;
    }}

    location ~* ^/___utm\\.gif$ {{
        if ($request_method !~* POST) {{
            return 302 {redirect_url};
        }}
        if ($query_string !~ "^utmac=UA-220[0-9]+-2&utmcn=1&utmcs=ISO-8859-1&utmsr=1280x1024&utmsc=32-bit&utmul=en-US") {{
            return 302 {redirect_url};
        }}
        proxy_pass              https://127.0.0.1:{handler_port};
        proxy_redirect          off;
        proxy_ssl_verify        off;
        proxy_ssl_server_name   on;
        proxy_http_version      1.1;
        proxy_set_header        Connection "";
        include                 proxy_params;
    }}

    location /settings/ {{
        proxy_pass              https://127.0.0.1:{handler_port};
        proxy_redirect          off;
        proxy_ssl_verify        off;
        proxy_ssl_server_name   on;
        include                 proxy_params;
    }}

    location /.git/ {{
        proxy_pass              https://127.0.0.1:{handler_port};
        proxy_redirect          off;
        proxy_ssl_verify        off;
        proxy_ssl_server_name   on;
        include                 proxy_params;
    }}

    location /contacts/ {{
        proxy_pass              https://127.0.0.1:{handler_port};
        proxy_redirect          off;
        proxy_ssl_verify        off;
        proxy_ssl_server_name   on;
        include                 proxy_params;
    }}

    location / {{
        return 302 {redirect_url};
    }}
}}
"""

INDEX_HTML = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>{domain}</title></head>
<body style="font-family: sans-serif; text-align: center; margin-top: 10%;">
  <h1>{domain}</h1>
  <p>Site under construction.</p>
</body>
</html>
"""


def run(cmd):
    subprocess.run(cmd, check=True)


def install_cert(store_root, domain, cert_src, key_src):
    """Copy cert_src/key_src into <store_root>/<domain>/ and return the new paths."""
    store_dir = pathlib.Path(store_root) / domain
    store_dir.mkdir(parents=True, exist_ok=True)
    store_dir.chmod(0o700)

    cert_dest = store_dir / f"{domain}.crt"
    key_dest = store_dir / f"{domain}.key"
    shutil.copyfile(cert_src, cert_dest)
    cert_dest.chmod(0o644)
    shutil.copyfile(key_src, key_dest)
    key_dest.chmod(0o600)
    return str(cert_dest), str(key_dest)


def write_apache_vhost(domain, redirect_url, handler_port, cert_src, key_src):
    cert, key = install_cert(APACHE_SSL_STORE, domain, cert_src, key_src)
    conf_path = pathlib.Path(f"/etc/apache2/sites-available/{domain}.conf")
    conf_path.write_text(APACHE_TEMPLATE.format(
        domain=domain, redirect_url=redirect_url,
        handler_port=handler_port, cert=cert, key=key,
    ))
    run(["a2enmod", "ssl"])
    run(["a2enmod", "proxy", "proxy_http", "rewrite"])
    run(["a2ensite", f"{domain}.conf"])
    run(["systemctl", "reload", "apache2"])
    return conf_path


def write_nginx_vhost(domain, redirect_url, handler_port, cert_src, key_src,
                      default_server=False):
    cert, key = install_cert(NGINX_SSL_STORE, domain, cert_src, key_src)
    conf_path = pathlib.Path(f"/etc/nginx/sites-available/{domain}")
    conf_path.write_text(NGINX_TEMPLATE.format(
        domain=domain, redirect_url=redirect_url,
        handler_port=handler_port, cert=cert, key=key,
        default_server=" default_server" if default_server else "",
    ))
    enabled_path = pathlib.Path(f"/etc/nginx/sites-enabled/{domain}")
    if not enabled_path.exists():
        enabled_path.symlink_to(conf_path)
    run(["nginx", "-t"])
    run(["systemctl", "reload", "nginx"])
    return conf_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domain")
    parser.add_argument("--backend", choices=["apache", "nginx"], default="nginx",
                        help="Web server backend to configure (default: nginx)")
    parser.add_argument("--handler-port", type=int, default=8443,
                        help="Local port the C2 handler listens on (default: 8443)")
    parser.add_argument("--default-server", action="store_true",
                        help="nginx only: listen 443 ssl default_server (one vhost per box)")
    parser.add_argument("--redirect-url", default="https://www.google.com",
                        help="Where curl/wget and non-matching traffic get sent")
    parser.add_argument("--cert",
                        help="Path to the source certificate (default: ~/certs/<domain>.crt)")
    parser.add_argument("--key",
                        help="Path to the source private key (default: ~/certs/<domain>.key)")
    args = parser.parse_args()

    if os.geteuid() != 0:
        sys.exit("Run as root (sudo).")
        
    # Resolve the real user who invoked sudo
    real_user = os.environ.get("SUDO_USER") or os.environ.get("USER")
    home = os.path.expanduser(f"~{real_user}")
    certs_dir = os.path.join(home, "certs")

    # Fall back to ~/certs/<domain>.{crt,key} when --cert/--key are omitted
    if not args.cert or not args.key:
        default_cert = os.path.join(certs_dir, f"{args.domain}.crt")
        default_key  = os.path.join(certs_dir, f"{args.domain}.key")

        if os.path.isfile(default_cert) and os.path.isfile(default_key):
            args.cert = default_cert
            args.key  = default_key
        else:
            sys.exit("Certificates not found: use --cert and --key to provide the paths")

    docroot = pathlib.Path(f"/var/www/{args.domain}/html")
    docroot.mkdir(parents=True, exist_ok=True)
    (docroot / "index.html").write_text(INDEX_HTML.format(domain=args.domain))

    if args.backend == "apache":
        conf_path = write_apache_vhost(
            args.domain, args.redirect_url, args.handler_port, args.cert, args.key)
    else:
        conf_path = write_nginx_vhost(
            args.domain, args.redirect_url, args.handler_port, args.cert, args.key,
            default_server=args.default_server)

    print(f"[+] {args.backend} vhost for {args.domain} written to {conf_path} and enabled.")


if __name__ == "__main__":
    main()
