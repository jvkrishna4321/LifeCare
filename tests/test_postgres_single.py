"""PostgreSQL single-user backend: no socket or Supabase services required."""
from pathlib import Path
import re
import subprocess
import tempfile
import pytest

pgserver=pytest.importorskip("pgserver")

def flatten(sql):
    return " ".join(line.split("--",1)[0].strip() for line in sql.splitlines())

def test_migrations_and_database_workflow():
    binpath=Path(pgserver.__file__).parent/"pginstall/bin"
    if not (binpath/"postgres").exists():
        pytest.skip("pgserver bundled PostgreSQL binary unavailable")
    with tempfile.TemporaryDirectory(prefix="lifecare-pg-") as tmp:
        subprocess.run([str(binpath/"initdb"),"-D",tmp,"-A","trust","--no-locale"],check=True,capture_output=True,text=True)
        fixture="""
        create role anon nologin; create role authenticated nologin;
        create schema auth; create schema extensions;
        create table auth.users(id uuid primary key,raw_user_meta_data jsonb);
        create function auth.uid() returns uuid language sql stable as $$
        select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;
        grant usage on schema auth,public,extensions to authenticated,anon;
        """
        commands=[fixture]+[p.read_text() for p in sorted(Path("supabase/migrations").glob("*.sql"))]+[Path("supabase/seed.sql").read_text()]+Path("tests/single_workflow.sql").read_text().split("@@")
        output=subprocess.run([str(binpath/"postgres"),"--single","-D",tmp,"postgres"],input="\n".join(map(flatten,commands))+"\n",text=True,capture_output=True,timeout=60)
        assert output.returncode==0,output.stderr
        assert not re.search(r"\b(ERROR|FATAL|PANIC):",output.stderr),output.stderr
        assert "LIFECARE_SQL_WORKFLOW_OK" in output.stdout,output.stdout
