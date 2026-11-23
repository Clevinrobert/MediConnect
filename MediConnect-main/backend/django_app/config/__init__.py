import pymysql

# Patch PyMySQL as MySQLdb for Django MySQL backend
pymysql.install_as_MySQLdb()

