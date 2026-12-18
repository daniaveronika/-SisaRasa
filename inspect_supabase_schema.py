
from backend.database import get_connection

def inspect_schema():
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT
                table_name,
                column_name,
                data_type,
                is_nullable
            FROM information_schema.columns
            WHERE table_schema = 'public'
            ORDER BY table_name, ordinal_position;
        """).fetchall()

    current_table = None

    print("\n=== STRUKTUR DATABASE SUPABASE ===\n")

    for row in rows:
        if current_table != row["table_name"]:
            current_table = row["table_name"]
            print(f"\nTABEL: {current_table}")

        print(
            f"  - {row['column_name']}: "
            f"{row['data_type']} "
            f"(nullable: {row['is_nullable']})"
        )

if __name__ == "__main__":
    inspect_schema()
