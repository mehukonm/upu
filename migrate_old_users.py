from pymongo import MongoClient

from config import Config


DRY_RUN = True
SOURCE_DATABASE = "OpenHeartsMusic"
TARGET_DATABASE = "UniversalTune"


def valid_id(document):
    value = document.get("_id")
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def migrate_collection(source_collection, target_collection, label):
    copied = 0
    skipped = 0
    errors = 0

    try:
        for document in source_collection.find({}, {"_id": 1}):
            record_id = valid_id(document)
            if record_id is None:
                skipped += 1
                continue

            if DRY_RUN:
                copied += 1
                continue

            try:
                target_collection.update_one(
                    {"_id": record_id},
                    {"$setOnInsert": {"_id": record_id}},
                    upsert=True,
                )
                copied += 1
            except Exception as error:
                errors += 1
                print(f"Error copying {label} id {record_id}: {type(error).__name__}")
    except Exception as error:
        errors += 1
        print(f"Error reading {label}: {type(error).__name__}")

    return copied, skipped, errors


def main():
    client = MongoClient(
        Config().MONGO_URL,
        serverSelectionTimeoutMS=12500,
        connectTimeoutMS=20000,
    )

    users_copied = chats_copied = skipped = errors = 0
    try:
        source_db = client[SOURCE_DATABASE]
        target_db = client[TARGET_DATABASE]

        users_copied, users_skipped, users_errors = migrate_collection(
            source_db["users"], target_db["users"], "user"
        )
        chats_copied, chats_skipped, chats_errors = migrate_collection(
            source_db["chats"], target_db["chats"], "chat"
        )
        skipped = users_skipped + chats_skipped
        errors = users_errors + chats_errors

        if DRY_RUN:
            print(
                f"DRY RUN: would copy {users_copied} users and "
                f"{chats_copied} chats. No database writes were made."
            )
            users_copied = chats_copied = 0
    except Exception as error:
        errors += 1
        print(f"Migration failed: {type(error).__name__}")
    finally:
        client.close()

    print(f"users copied: {users_copied}")
    print(f"chats copied: {chats_copied}")
    print(f"skipped: {skipped}")
    print(f"errors: {errors}")


if __name__ == "__main__":
    main()
