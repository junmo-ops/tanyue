from forum_backend.api.services import *  # noqa: F401,F403
from forum_backend.api.server import *  # noqa: F401,F403
from forum_backend.api.server import run_server


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Discuz Reader")
    access = parser.add_mutually_exclusive_group()
    access.add_argument("--host", help="显式指定监听地址，关闭自动局域网发现")
    access.add_argument("--trusted-lan", action="store_true", help="本机和同一私有子网免登录，不启用 Tailscale")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--config", default=DEFAULT_CONFIG)
    args = parser.parse_args()
    if args.trusted_lan:
        print('同一子网内的设备可免登录读写，请仅在可信网络使用。')
        print('请保持此窗口打开，按 Ctrl+C 停止服务。')
    try:
        run_server(args.config, args.host or DEFAULT_HOST, args.port,
                   auto_lan=args.host is None, trusted_lan=args.trusted_lan)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
