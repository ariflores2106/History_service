#!/bin/bash
cd ~/proyecto_chat
source .venv/bin/activate

# === MAÑANA SOLO CAMBIA ESTOS 5 VALORES CON LOS DATOS DE TU EQUIPO ===
export ORACLE_USER="HISTORY_SERVICE_USER"
export ORACLE_PASSWORD="ChangeMe_Hist#2026"
export ORACLE_DSN="IP_DE_ORACLE:1521/ORCLPDB1"
export AUTH_SERVICE_BASE_URL="http://IP_DE_SANTI:8005"
export AUDIT_SERVICE_BASE_URL="http://IP_DE_SAASIL:8007"
# =====================================================================

echo "=================================================="
echo "Tu IP para Virgilio, Eric y Misael (puerto 8003):"
hostname -I
echo "=================================================="
uvicorn history_service.main:app --host 0.0.0.0 --port 8003
