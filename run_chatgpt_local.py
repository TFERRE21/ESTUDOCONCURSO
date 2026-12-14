"""Run the personal edition on your own computer. Never on a shared web host."""
import argparse
import os
import secrets
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description="EstudoConcurso — modo pessoal ChatGPT")
    p.add_argument("command",choices=["connect","accounts","models","select","disconnect","serve"])
    p.add_argument("--account",help="ID de uma conexão existente (para reautorizar)")
    p.add_argument("--model",help="Modelo da lista autorizada")
    p.add_argument("--owner-email",help="E-mail da sua conta local EstudoConcurso")
    args=p.parse_args()
    os.environ["AI_PROVIDER"]="chatgpt_plan"
    os.environ["ESTUDOCONCURSO_PERSONAL_LOCAL"]="1"
    import chatgpt_plan as plan
    try:
        with plan.lock():
            if args.command=="connect":
                print("O login abre no navegador oficial. Confira permissões e desative o uso de créditos extras em https://chatgpt.com/settings/usage se quiser utilizar somente a franquia.")
                if input("Deseja autorizar o EstudoConcurso pessoal? [s/N] ").strip().lower()!="s":return
                print("Conta conectada:",plan.sign_in(args.account))
                print("Modelos disponíveis:")
                for slug,label in plan.models():print(slug,"—",label)
                choice=input("Digite o identificador do modelo escolhido: ").strip()
                plan.select_model(choice)
                print("Conexão configurada. Gerencie a franquia em https://chatgpt.com/settings/usage")
            elif args.command=="accounts":
                for cid,email,active in plan.accounts():print(cid,email,"(ativa)" if active else "")
            elif args.command=="models":
                for slug,label in plan.models():print(slug,"—",label)
            elif args.command=="select":
                if not args.model:raise ValueError("Informe --model com o identificador escolhido.")
                plan.select_model(args.model);print("Modelo selecionado.")
            elif args.command=="disconnect":
                confirmed=plan.sign_out()
                print("Sessão local encerrada." if confirmed else "Sessão local encerrada. Revogação remota não confirmada; desconecte em ChatGPT > Configurações.")
            else:
                email=(args.owner_email or input("E-mail da conta pessoal EstudoConcurso: ")).strip().lower()
                if not email or "@" not in email:raise ValueError("Informe o e-mail do proprietário.")
                os.environ["ESTUDOCONCURSO_OWNER_EMAIL"]=email
                if not plan.ready():print("ChatGPT ainda não conectado. Use connect com o servidor parado.")
                # The local edition deliberately never points to the production database.
                # Copy/migrate a backup separately, after checking ownership and integrity.
                plan.ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
                secret_path=plan.ROOT/"local-session.key"
                if not secret_path.exists():
                    fd=os.open(secret_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                    with os.fdopen(fd,"w") as f:f.write(secrets.token_urlsafe(48))
                os.environ["SECRET_KEY"]=secret_path.read_text().strip()
                os.environ["DATABASE_URL"]="sqlite:///"+(plan.ROOT/"local-study.sqlite3").resolve().as_posix()
                os.environ["DB_CONNECTION_SOURCE"]="auto"
                os.environ["COOKIE_SECURE"]="0"
                os.environ["QUESTION_CENTER_ENABLED"]="0"
                from app import app
                print("Abra http://127.0.0.1:5000 e entre com sua conta local. Dados da VPS não foram migrados.")
                app.run(host="127.0.0.1",port=5000,debug=False,use_reloader=False,threaded=False)
    except Exception as exc:
        # Never dump an OAuth error or stack trace containing credentials.
        print("Operação não concluída. Confira a configuração local e as permissões do ChatGPT.")
        if isinstance(exc,ValueError) and type(exc) is ValueError and str(exc).startswith(("ChatGPT","OpenAI recusou","Não foi possível","Informe","Cofre","Modelo não","Configure um cofre","A conta não","Registro OAuth","Autorização não","Sessão OAuth","Conecte")):
            print(str(exc))
        raise SystemExit(1) from None

if __name__=="__main__":main()
