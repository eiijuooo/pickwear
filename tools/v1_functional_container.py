"""Three isolated Linux HTTP workers; no production env, volumes or AI key."""
import os
from pathlib import Path
import subprocess

processes=[]
for role,port in [('rec',19403),('search',19402),('gateway',19400)]:
    file=(Path(os.environ['PICKWEAR_GUIDANCE_TEST_DIR'])/(f'linux-{role}.log')).open('a')
    processes.append(subprocess.Popen(['python','/app/tools/search_guidance_http_runtime.py',
        '--role',role,'--name','linux-'+role,'--port',str(port),'--search-port','19401'],stdout=file,stderr=subprocess.STDOUT))
for process in processes:
    if process.wait():raise SystemExit('isolated worker failed')
