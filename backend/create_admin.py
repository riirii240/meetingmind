"""Crée le premier compte administrateur (ou promeut un compte existant)."""
import getpass

from db import Base, SessionLocal, engine
from models import User
from security import hash_password

Base.metadata.create_all(bind=engine)

email = input("Email de l'admin : ").strip().lower()

with SessionLocal() as db:
    user = db.query(User).filter(User.email == email).first()
    if user:
        user.role = "admin"
        print(f"✅ {user.name} est maintenant administrateur.")
    else:
        name = input("Nom : ").strip()
        password = getpass.getpass("Mot de passe (8 caractères min.) : ")
        if len(password) < 8:
            raise SystemExit("❌ Mot de passe trop court.")
        db.add(User(name=name, email=email,
                    hashed_password=hash_password(password), role="admin"))
        print(f"✅ Compte admin créé pour {email}.")
    db.commit()
