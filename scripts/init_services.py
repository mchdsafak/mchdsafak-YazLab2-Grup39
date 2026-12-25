"""Kafka topic'lerini ve ClickHouse tablolarını oluşturur; var olanlara dokunmaz.

Docker Compose'daki init servisi diğer servislerden önce çalıştırır.
"""
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from confluent_kafka import KafkaError, KafkaException
from confluent_kafka.admin import AdminClient, NewTopic

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "simulation"))
from generate_routes import load_yaml  # noqa: E402

SCHEMA = ROOT / "spark" / "clickhouse" / "schema.sql"


def create_topics() -> None:
    kafka = load_yaml("settings.yaml")["kafka"]
    servers = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", kafka["bootstrap_servers"])
    admin = AdminClient({"bootstrap.servers": servers})
    topics = [NewTopic(name, 1, 1) for name in kafka["topics"].values()]
    for name, future in admin.create_topics(topics).items():
        try:
            future.result()
            print(f"Topic oluşturuldu: {name}")
        except KafkaException as error:
            if error.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
                raise
            print(f"Topic zaten var: {name}")


def create_tables() -> None:
    url = os.environ["CLICKHOUSE_URL"] + "/?" + urllib.parse.urlencode(
        {"database": os.environ["CLICKHOUSE_DB"]})
    headers = {"X-ClickHouse-User": os.environ["CLICKHOUSE_USER"],
               "X-ClickHouse-Key": os.environ["CLICKHOUSE_PASSWORD"]}
    # Yorumlar içinde noktalı virgül olabilir; ayırmadan önce atılır
    lines = [line.split("--")[0] for line in SCHEMA.read_text(encoding="utf-8").splitlines()]
    for statement in filter(str.strip, "\n".join(lines).split(";")):
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    url, data=statement.encode("utf-8"), headers=headers), timeout=30):
                pass
        except urllib.error.HTTPError as error:
            raise SystemExit(f"ClickHouse hatası: {error.read().decode('utf-8', 'replace')}")
    print("ClickHouse tabloları hazır.")


if __name__ == "__main__":
    create_topics()
    create_tables()
