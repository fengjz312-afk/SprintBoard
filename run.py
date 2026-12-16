"""启动 SprintBoard 开发服务器：python run.py [--port 5000] [--host 127.0.0.1]"""
import argparse

from sprintboard import create_app

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SprintBoard 服务器")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    app = create_app()
    print(f"SprintBoard 已启动：http://{args.host}:{args.port}  数据库：{app.config['DATABASE']}")
    app.run(host=args.host, port=args.port, threaded=True, debug=False)
