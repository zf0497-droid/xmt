"""Fix double-encoded UTF-8 strings in the database."""
import sqlite3

def fix_encoding(text):
    """Fix double or triple-encoded UTF-8 string."""
    if not text:
        return text

    # Try multiple times to fix nested encoding issues
    for _ in range(3):
        try:
            fixed = text.encode('latin-1').decode('utf-8')
            if fixed != text:
                text = fixed
            else:
                break
        except (UnicodeDecodeError, UnicodeEncodeError):
            break

    return text

def main():
    conn = sqlite3.connect('data/db/monitor.db')
    cursor = conn.cursor()

    # Fix authors table
    cursor.execute("SELECT id, nickname, signature FROM authors")
    rows = cursor.fetchall()

    fixed_count = 0
    for row_id, nickname, signature in rows:
        fixed_nickname = fix_encoding(nickname) if nickname else nickname
        fixed_signature = fix_encoding(signature) if signature else signature

        if fixed_nickname != nickname or fixed_signature != signature:
            cursor.execute(
                "UPDATE authors SET nickname = ?, signature = ? WHERE id = ?",
                (fixed_nickname, fixed_signature, row_id)
            )
            fixed_count += 1
            if fixed_count <= 5:
                print(f"Fixed ID {row_id}: {nickname} -> {fixed_nickname}")

    conn.commit()
    print(f"\nTotal fixed: {fixed_count} records")
    conn.close()

if __name__ == "__main__":
    main()
