import sqlite3

conn = sqlite3.connect('candidatos.db')  
cursor = conn.cursor()

cursor.executescript(open('create_database.sql').read())

conn.commit()
conn.close()