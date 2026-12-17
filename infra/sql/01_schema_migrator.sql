-- =============================================================================
-- 01_schema_migrator.sql
-- Ejecutado exclusivamente por la cuenta de migraciones (medistock_migrator).
-- La cuenta de ejecución de la API (medistock_app) NO tiene permiso CREATE.
-- =============================================================================

CREATE TABLE IF NOT EXISTS organizaciones (
    id          SERIAL PRIMARY KEY,
    slug        VARCHAR(64) NOT NULL UNIQUE,
    nombre      VARCHAR(120) NOT NULL,
    activo      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS usuarios (
    id            SERIAL PRIMARY KEY,
    org_id        INTEGER NOT NULL REFERENCES organizaciones(id) ON DELETE RESTRICT,
    email         VARCHAR(150) NOT NULL UNIQUE,
    nombre        VARCHAR(120) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    rol           VARCHAR(32) NOT NULL CHECK (rol IN ('admin_org', 'capturista', 'lector')),
    activo        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_usuarios_org_id ON usuarios(org_id);

CREATE TABLE IF NOT EXISTS insumos (
    id            SERIAL PRIMARY KEY,
    org_id        INTEGER NOT NULL REFERENCES organizaciones(id) ON DELETE RESTRICT,
    codigo        VARCHAR(40) NOT NULL,
    nombre        VARCHAR(140) NOT NULL,
    categoria     VARCHAR(80) NOT NULL,
    unidad        VARCHAR(32) NOT NULL,
    stock_actual  INTEGER NOT NULL CHECK (stock_actual >= 0),
    stock_minimo  INTEGER NOT NULL CHECK (stock_minimo >= 0),
    activo        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_insumos_org_codigo UNIQUE (org_id, codigo)
);

CREATE INDEX IF NOT EXISTS idx_insumos_org_id ON insumos(org_id);

CREATE TABLE IF NOT EXISTS movimientos_inventario (
    id          SERIAL PRIMARY KEY,
    org_id      INTEGER NOT NULL REFERENCES organizaciones(id) ON DELETE RESTRICT,
    insumo_id   INTEGER NOT NULL REFERENCES insumos(id) ON DELETE RESTRICT,
    usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE RESTRICT,
    tipo        VARCHAR(20) NOT NULL CHECK (tipo IN ('ENTRADA', 'SALIDA', 'AJUSTE')),
    cantidad    INTEGER NOT NULL CHECK (cantidad > 0),
    motivo      VARCHAR(240) NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_movimientos_org_insumo ON movimientos_inventario(org_id, insumo_id);

-- Tabla dedicada exclusivamente a la demostración de Control de Acceso Discrecional (DAC)
-- y prueba P07 (GRANT SELECT / REVOKE SELECT) sin alterar tablas operativas.
CREATE TABLE IF NOT EXISTS dac_prueba_auditoria (
    id          SERIAL PRIMARY KEY,
    etiqueta    VARCHAR(80) NOT NULL,
    valor       VARCHAR(120) NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO dac_prueba_auditoria (etiqueta, valor)
VALUES ('dac-demo-1', 'Registro de prueba para GRANT/REVOKE SELECT')
ON CONFLICT DO NOTHING;
