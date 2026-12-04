# PyMySQL naudojamas kaip MySQL tvarkyklė (nereikia kompiliuoti mysqlclient).
try:
    import pymysql

    pymysql.install_as_MySQLdb()
except ImportError:
    pass
