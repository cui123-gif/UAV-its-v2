"""Configure local integrations without putting credentials in command history."""
from getpass import getpass
from pathlib import Path
import re

from dotenv import set_key


def main():
    target = Path(__file__).resolve().parents[1] / ".env"
    if not target.exists():
        raise SystemExit("请先根据 .env.example 初始化根目录 .env，保留数据库和 JWT 配置。")
    print("输入内容不会回显。直接回车保留原值。")
    for field, title in [("DEEPSEEK_API_KEY", "DeepSeek API Key")]:
        value = getpass(title + " > ").strip()
        if not value:
            continue
        if not re.fullmatch(r"[A-Za-z0-9_-]{12,256}", value):
            raise SystemExit("格式异常，请只粘贴密钥，不含引号或变量名。")
        set_key(str(target), field, value, quote_mode="never")
        print(field, "已保存")
    print("本机请依次运行 stop-ps.bat、start-ps.bat。容器部署请重新构建。")


if __name__ == "__main__":
    main()
