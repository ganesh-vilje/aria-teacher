import asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from config import settings

async def migrate():
    engine = create_async_engine(settings.DATABASE_URL)
    async with engine.begin() as conn:
        print("Checking/Adding missing columns in 'students' table...")
        
        # Add email
        try:
            await conn.execute(text("ALTER TABLE students ADD COLUMN email VARCHAR(100)"))
            print("Added column 'email'")
        except Exception as e:
            if "already exists" in str(e):
                print("Column 'email' already exists.")
            else:
                print(f"Error adding 'email': {e}")
        
        # Add password_hash
        try:
            await conn.execute(text("ALTER TABLE students ADD COLUMN password_hash VARCHAR(200)"))
            print("Added column 'password_hash'")
        except Exception as e:
            if "already exists" in str(e):
                print("Column 'password_hash' already exists.")
            else:
                print(f"Error adding 'password_hash': {e}")

        # Set default values for existing rows if any
        await conn.execute(text("UPDATE students SET email = id || '@example.com' WHERE email IS NULL"))
        await conn.execute(text("UPDATE students SET password_hash = 'nopass' WHERE password_hash IS NULL"))

        # Add constraints
        try:
            await conn.execute(text("ALTER TABLE students ALTER COLUMN email SET NOT NULL"))
            await conn.execute(text("ALTER TABLE students ALTER COLUMN password_hash SET NOT NULL"))
            await conn.execute(text("ALTER TABLE students ADD CONSTRAINT students_email_key UNIQUE (email)"))
            print("Added NOT NULL and UNIQUE constraints.")
        except Exception as e:
            print(f"Constraint application log (may already exist): {e}")

        print("Migration complete.")
    await engine.dispose()

if __name__ == "__main__":
    asyncio.run(migrate())
