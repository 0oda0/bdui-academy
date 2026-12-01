import logging
import time
from repository import Repository

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("outbox")

def main():
    repo = Repository()
    try:
        while True:
            try:
                delivered = repo.sync_once()
                if delivered:
                    log.info("outbox snapshot delivered")
                else:
                    time.sleep(1)
            except Exception:
                log.exception("delivery failed; will retry")
                time.sleep(2)
    finally:
        repo.close()

if __name__ == "__main__":
    main()
