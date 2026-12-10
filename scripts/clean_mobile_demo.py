"""Remove only unchanged built-in records from the retired generic demo seed."""
import argparse
from pathlib import Path
import sqlite3


INSTANCES = {"ins_seed1":"医院办公场景", "ins_seed2":"私有水务红蓝对抗复盘",
             "ins_seed3":"园区网络基础排障", "ins_seed4":"政务日志审计实训"}
TEMPLATES = {"园区网络基础排障","电力调度专网攻防演练","市政水务攻防演练模板","医院勒索事件响应演练",
             "政务外网渗透测试","金融红蓝对抗实战演练","交通信号控制网安全评估","高校网络安全教学实验环境",
             "工控PLC漏洞复现环境","零信任办公环境改造验证","智慧园区视频专网演练","水利泵站工控安全实训"}


def cleanup(path, backup):
    if not path.is_file() or backup.exists():
        raise ValueError("需要现有数据库和未使用的备份文件名")
    with sqlite3.connect(str(path)) as db:
        with sqlite3.connect(str(backup)) as copy: db.backup(copy)
        db.execute("BEGIN IMMEDIATE")
        ids=[i for i,n in db.execute("SELECT id,name FROM instances") if INSTANCES.get(i)==n]
        events=0
        for i in ids:
            events+=db.execute("DELETE FROM dispatch_events WHERE instance_id=?",(i,)).rowcount
            db.execute("DELETE FROM instances WHERE id=? AND name=?",(i,INSTANCES[i]))
        templates=0
        for name in TEMPLATES:
            templates+=db.execute("""DELETE FROM templates WHERE name=? AND source='rule-engine'
                AND COALESCE(json_extract(topology,'$.meta.scene'),'')=''
                AND NOT EXISTS (SELECT 1 FROM instances WHERE template_id=templates.id)""",(name,)).rowcount
        print("Removed instances, templates, associated events:",len(ids),templates,events)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("database",type=Path)
    parser.add_argument("backup",type=Path)
    args=parser.parse_args()
    cleanup(args.database,args.backup)

