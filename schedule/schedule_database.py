from peewee import Model, CharField, ForeignKeyField, IntegerField, DatabaseProxy, Database, TimeField
from enum import Enum
#
from playhouse.migrate import SqliteMigrator, migrate


#
DATABASE_VERSION = 4

database_proxy = DatabaseProxy()


class CourseStatus(Enum):
    #
    #
    UNKNOWN = 1
    #
    CHECKED = 2
    #
    NORMAL = 3
    #
    LEAVE = 4
    #
    LATE = 5
    #
    ABSENT = 6
    #
    NO_CHECK = 7


class BaseModel(Model):
    class Meta:
        database = database_proxy


class Course(BaseModel):
    name = CharField()


class Exam(BaseModel):
    name = CharField()
    location = CharField(null=True)
    week_number = IntegerField(index=True)
    day_of_week = IntegerField()
    seat_number = CharField(null=True)
    #
    start_time = IntegerField()
    #
    start_exact_time = TimeField()
    end_time = IntegerField()
    end_exact_time = TimeField()
    term_number = CharField()
    course = ForeignKeyField(model=Course, null=False)


class CourseInstance(BaseModel):
    course = ForeignKeyField(model=Course)
    day_of_week = IntegerField()
    end_time = IntegerField()
    location = CharField(null=True)
    start_time = IntegerField()
    status = IntegerField(default=1)
    teacher = CharField(null=True)
    week_number = IntegerField(index=True)
    #
    manual = IntegerField(default=0)
    #
    term_number = CharField()
    #
    name = CharField()


class Config(BaseModel):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    key = CharField()
    value = CharField()


class Term(BaseModel):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    term_number = CharField(primary_key=True, unique=True)
    start_date = CharField()


def create_tables(new_database: Database):
    new_database.connect(reuse_if_open=True)
    with new_database:
        new_database.create_tables([Course, CourseInstance, Config, Term, Exam])
    set_config("database_version", str(DATABASE_VERSION))


def set_database(new_database: Database):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    database_proxy.initialize(new_database)


def get_config(key: str):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    return Config.get(Config.key == key).value


def set_config(key: str, value: str):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    config = Config.get_or_none(Config.key == key)
    if config is None:
        Config.create(key=key, value=value)
    else:
        config.value = value
        config.save()


def _upgrade(old_version: int, new_version: int):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if old_version != new_version - 1:
        raise ValueError('\u53ea\u80fd\u5347\u7ea7\u4e00\u4e2a\u7248\u672c')

    database: Database = database_proxy.obj
    if database is None:
        raise ValueError('\u6570\u636e\u5e93\u5bf9\u8c61\u672a\u521d\u59cb\u5316')

    if old_version == 1 and new_version == 2:
        #
        with database:
            database.create_tables([Term])
        set_config("database_version", str(new_version))
    if old_version == 2 and new_version == 3:
        #
        migrator = SqliteMigrator(database)
        with database.atomic():
            migrate(
                migrator.add_column("courseinstance", "name", CharField(null=True))
            )
        #
        for instance in CourseInstance.select():
            instance.name = instance.course.name
            instance.save()
        set_config("database_version", str(new_version))
    if old_version == 3 and new_version == 4:
        #
        with database:
            database.create_tables([Exam])
        set_config("database_version", str(new_version))


def upgrade(old_version: int, new_version: int):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if old_version > new_version:
        return

    if old_version < new_version - 1:
        for i in range(old_version, new_version):
            _upgrade(i, i + 1)
    else:
        _upgrade(old_version, new_version)


def _downgrade(old_version: int, new_version: int):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if old_version != new_version + 1:
        raise ValueError('\u53ea\u80fd\u964d\u7ea7\u4e00\u4e2a\u7248\u672c')

    database: Database = database_proxy.obj
    if database is None:
        raise ValueError('\u6570\u636e\u5e93\u5bf9\u8c61\u672a\u521d\u59cb\u5316')

    if old_version == 2 and new_version == 1:
        #
        with database:
            database.drop_tables([Term])
        set_config("database_version", str(new_version))
    if old_version == 3 and new_version == 2:
        #
        migrator = SqliteMigrator(database)
        with database.atomic():
            migrate(migrator.drop_column("courseinstance", "name"))
        set_config("database_version", str(new_version))
    if old_version == 4 and new_version == 3:
        #
        migrator = SqliteMigrator(database)
        with database.atomic():
            migrate(
                migrator.drop_table("exam")
            )
        set_config("database_version", str(new_version))


def downgrade(old_version: int, new_version: int):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    if old_version < new_version:
        return

    if old_version > new_version + 1:
        for i in range(old_version, new_version, -1):
            _downgrade(i, i - 1)
    else:
        _downgrade(old_version, new_version)
