-- =============================================================================
-- 02_roles_least_privilege.sql
-- Configura principio de mínimo privilegio en PostgreSQL:
-- 1) Revoca CREATE en schema public a PUBLIC (evita que medistock_app cree tablas).
-- 2) Otorga a medistock_app solo DML (SELECT, INSERT, UPDATE, DELETE) en tablas de negocio.
-- 3) Crea un rol secundario medistock_dac_tester para demostrar DAC (GRANT/REVOKE SELECT).
--
-- NOTA: Sustituir los placeholders antes de ejecutar en AWS RDS, o usar el
-- script de inicialización que inyecta las contraseñas desde variables de entorno.
-- =============================================================================

-- Revocar permiso de crear objetos en public a cualquier usuario no dueño
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- Asegurar uso del esquema para la cuenta de ejecución (sin CREATE)
GRANT USAGE ON SCHEMA public TO medistock_app;

-- Permisos DML mínimos sobre tablas operativas (sin DDL, sin TRUNCATE)
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
    organizaciones,
    usuarios,
    insumos,
    movimientos_inventario
TO medistock_app;

-- Permiso sobre secuencias necesario para INSERT con SERIAL
GRANT USAGE, SELECT ON SEQUENCE
    organizaciones_id_seq,
    usuarios_id_seq,
    insumos_id_seq,
    movimientos_inventario_id_seq
TO medistock_app;

-- Asegurar explícitamente que medistock_app NO tenga permisos sobre dac_prueba_auditoria inicialmente
REVOKE ALL ON TABLE dac_prueba_auditoria FROM medistock_app;
REVOKE ALL ON TABLE dac_prueba_auditoria FROM PUBLIC;

-- Rol adicional para demostrar DAC (P07): propietario concede y revoca SELECT
GRANT USAGE ON SCHEMA public TO medistock_dac_tester;
REVOKE ALL ON TABLE dac_prueba_auditoria FROM medistock_dac_tester;
