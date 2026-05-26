from database import engine
from sqlalchemy import text
conn = engine.connect()
conn.execute(text('DELETE FROM notes WHERE title=:t'), {'t': 'Untitled'})
conn.commit()
conn.close()
print('Done')
