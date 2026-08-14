from database.connection import get_connection


def main():
    try:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT version();")
        version = cursor.fetchone()

        print("✅ Connected Successfully!")
        print(version[0])

        cursor.close()
        conn.close()

    except Exception as e:
        print("❌ Connection Failed")
        print(e)


if __name__ == "__main__":
    main()