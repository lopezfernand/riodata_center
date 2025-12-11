import os
from datetime import date

from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from dotenv import load_dotenv
from sqlalchemy import or_

# -----------------------
# Configuración básica
# -----------------------
load_dotenv()  # lee variables desde .env

app = Flask(__name__)
app.config["SECRET_KEY"] = "cambia-esto-luego"

# DB: usamos DATABASE_URL (Render) o SQLite si no existe
db_url = os.getenv("DATABASE_URL", "sqlite:///riodata.db")

# Parche por si algún día viene como postgres:// en vez de postgresql://
if db_url and db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


# -----------------------
# Modelo: Cliente de RíoData Center
# -----------------------
class Cliente(db.Model):
    __tablename__ = "clientes_riodc"  # tabla exclusiva de este proyecto

    id = db.Column(db.Integer, primary_key=True)
    nombre_empresa = db.Column(db.String(120), nullable=False)
    contacto = db.Column(db.String(120))
    correo = db.Column(db.String(120))
    plan = db.Column(db.String(80))
    fecha_alta = db.Column(db.Date, default=date.today)
    estado = db.Column(db.String(20), default="Activo")

    def to_dict(self):
        return {
            "id": self.id,
            "nombre_empresa": self.nombre_empresa,
            "contacto": self.contacto,
            "correo": self.correo,
            "plan": self.plan,
            "fecha_alta": self.fecha_alta.isoformat() if self.fecha_alta else None,
            "estado": self.estado,
        }


# -----------------------
# Comando para inicializar DB
# -----------------------
@app.cli.command("init-db")
def init_db():
    """Crea las tablas en la base de datos."""
    db.create_all()
    print("✅ Base de datos inicializada.")


# -----------------------
# Rutas web (página de empresa + CRUD HTML)
# -----------------------

@app.route("/")
def home():
    # Página principal de la empresa RíoData Center
    return render_template("empresa.html")


@app.route("/clientes")
def listar_clientes():
    # Parámetros de filtro
    estado_filtro = request.args.get("estado", "todos")
    q = request.args.get("q", "").strip()

    query = Cliente.query

    # Filtro por estado
    if estado_filtro != "todos":
        query = query.filter(Cliente.estado == estado_filtro)

    # Buscador por nombre de empresa o contacto
    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                Cliente.nombre_empresa.ilike(like),
                Cliente.contacto.ilike(like),
            )
        )

    clientes = query.order_by(Cliente.id.desc()).all()

    # KPIs simples
    total_clientes = Cliente.query.count()
    total_activos = Cliente.query.filter_by(estado="Activo").count()
    total_suspendidos = Cliente.query.filter_by(estado="Suspendido").count()
    total_cancelados = Cliente.query.filter_by(estado="Cancelado").count()

    return render_template(
        "clientes_list.html",
        clientes=clientes,
        total_clientes=total_clientes,
        total_activos=total_activos,
        total_suspendidos=total_suspendidos,
        total_cancelados=total_cancelados,
        estado_filtro=estado_filtro,
        q=q,
    )


@app.route("/clientes/nuevo", methods=["GET", "POST"])
def nuevo_cliente():
    if request.method == "POST":
        nombre_empresa = request.form.get("nombre_empresa")
        contacto = request.form.get("contacto")
        correo = request.form.get("correo")
        plan = request.form.get("plan")
        estado = request.form.get("estado") or "Activo"

        if not nombre_empresa:
            flash("El nombre de la empresa es obligatorio.", "error")
            return redirect(url_for("nuevo_cliente"))

        cliente = Cliente(
            nombre_empresa=nombre_empresa,
            contacto=contacto,
            correo=correo,
            plan=plan,
            estado=estado,
        )
        db.session.add(cliente)
        db.session.commit()

        flash("Cliente creado correctamente.", "success")
        return redirect(url_for("listar_clientes"))

    return render_template("cliente_form.html", cliente=None)


@app.route("/clientes/<int:cliente_id>/editar", methods=["GET", "POST"])
def editar_cliente(cliente_id):
    cliente = Cliente.query.get_or_404(cliente_id)

    if request.method == "POST":
        nombre_empresa = request.form.get("nombre_empresa")
        contacto = request.form.get("contacto")
        correo = request.form.get("correo")
        plan = request.form.get("plan")
        estado = request.form.get("estado") or "Activo"

        if not nombre_empresa:
            flash("El nombre de la empresa es obligatorio.", "error")
            return redirect(url_for("editar_cliente", cliente_id=cliente.id))

        cliente.nombre_empresa = nombre_empresa
        cliente.contacto = contacto
        cliente.correo = correo
        cliente.plan = plan
        cliente.estado = estado

        db.session.commit()

        flash("Cliente actualizado correctamente.", "success")
        return redirect(url_for("listar_clientes"))

    return render_template("cliente_form.html", cliente=cliente)


@app.route("/clientes/<int:cliente_id>/eliminar", methods=["POST"])
def eliminar_cliente(cliente_id):
    cliente = Cliente.query.get_or_404(cliente_id)
    db.session.delete(cliente)
    db.session.commit()
    flash("Cliente eliminado.", "success")
    return redirect(url_for("listar_clientes"))


# -----------------------
# API REST (CRUD JSON)
# -----------------------

# GET: lista de clientes | POST: crear cliente
@app.route("/api/clientes", methods=["GET", "POST"])
def api_clientes():
    if request.method == "GET":
        clientes = Cliente.query.order_by(Cliente.id.desc()).all()
        return jsonify([c.to_dict() for c in clientes])

    if request.method == "POST":
        data = request.get_json() or {}

        nombre_empresa = data.get("nombre_empresa")
        if not nombre_empresa:
            return jsonify({"error": "nombre_empresa es obligatorio"}), 400

        cliente = Cliente(
            nombre_empresa=nombre_empresa,
            contacto=data.get("contacto"),
            correo=data.get("correo"),
            plan=data.get("plan"),
            estado=data.get("estado") or "Activo",
        )
        db.session.add(cliente)
        db.session.commit()

        return jsonify(cliente.to_dict()), 201


# GET: detalle | PUT: actualizar | DELETE: eliminar
@app.route("/api/clientes/<int:cliente_id>", methods=["GET", "PUT", "DELETE"])
def api_cliente_detalle(cliente_id):
    cliente = Cliente.query.get_or_404(cliente_id)

    if request.method == "GET":
        return jsonify(cliente.to_dict())

    if request.method == "PUT":
        data = request.get_json() or {}

        nombre_empresa = data.get("nombre_empresa") or cliente.nombre_empresa
        cliente.nombre_empresa = nombre_empresa
        cliente.contacto = data.get("contacto", cliente.contacto)
        cliente.correo = data.get("correo", cliente.correo)
        cliente.plan = data.get("plan", cliente.plan)
        cliente.estado = data.get("estado", cliente.estado)

        db.session.commit()
        return jsonify(cliente.to_dict())

    if request.method == "DELETE":
        db.session.delete(cliente)
        db.session.commit()
        return jsonify({"message": "Cliente eliminado"}), 204


# -----------------------
# Arranque local
# -----------------------
if __name__ == "__main__":
    # Modo desarrollo local
    app.run(host="0.0.0.0", port=5000, debug=True)