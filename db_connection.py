import mysql.connector as cn

#connecion
def get_connection():
    conn = cn.connect(
        host="localhost",
        user="root",
        port="3306",
        password="actowiz",
        database="kia_db"
    )
    return conn