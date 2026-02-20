CREATE TABLE IF NOT EXISTS candidatos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cedula TEXT NOT NULL,
    apellidos TEXT,
    clasificacion TEXT DEFAULT 'pendiente', 
    fecha_procesamiento DATETIME DEFAULT CURRENT_TIMESTAMP,
    duracion_segundos REAL,
    UNIQUE(cedula)  -- evita duplicados si el bot se reinicia
);

CREATE TABLE IF NOT EXISTS titulos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cedula TEXT NOT NULL,
    institucion TEXT,
    titulo TEXT,
    nivel TEXT,          
    fecha_registro TEXT,
    fecha_consulta DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (cedula) REFERENCES candidatos(cedula)
);

CREATE TABLE IF NOT EXISTS delitos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cedula TEXT NOT NULL,
    delito TEXT,
    estado_persona TEXT,   -- sospechoso, aprehendido, procesado
    fecha_consulta DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (cedula) REFERENCES candidatos(cedula)
);
