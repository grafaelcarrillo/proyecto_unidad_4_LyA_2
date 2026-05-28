import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox, filedialog
import re
import csv
import os

# ══════════════════════════════════════════════════════════════════════
#  CONFIGURACIÓN DEL LENGUAJE
# ══════════════════════════════════════════════════════════════════════
RE_IDENTIFICADOR = re.compile(r'^-[A-Z][a-z]+[0-9]*$')
TIPOS_DATO       = {'ENTERAS', 'CANENI', 'RIAL'}
PALABRAS_RES     = {'for', 'while', 'return'} | TIPOS_DATO

RE_REAL   = re.compile(r'^\d+\.\d+$')
RE_ENTERO = re.compile(r'^\d+$')
RE_CADENA = re.compile(r'^"[^"]*"$')

OPERADORES_ARIT = {'+', '*', '/', '%'}
OPERADORES_REL  = {'>', '<', '>=', '<=', '!=', '=='}
OPERADORES_LOG  = {'&&', '||'}
MISCELANEOS     = {'(', ')', '{', '}', ',', ';'}


def tipo_constante(lex):
    if RE_CADENA.match(lex): return 'CANENI'
    if RE_REAL.match(lex):   return 'RIAL'
    if RE_ENTERO.match(lex): return 'ENTERAS'
    return None


# ══════════════════════════════════════════════════════════════════════
#  ANALIZADOR LÉXICO
# ══════════════════════════════════════════════════════════════════════
def tokenizar(codigo):
    tokens = []
    for num_linea, linea in enumerate(codigo.split('\n'), 1):
        pos = 0
        n   = len(linea)
        while pos < n:
            c = linea[pos]
            if c in (' ', '\t'):
                pos += 1; continue

            # Cadena entre comillas
            if c == '"':
                fin = linea.find('"', pos + 1)
                if fin == -1:
                    tokens.append((linea[pos:], num_linea)); break
                tokens.append((linea[pos:fin+1], num_linea))
                pos = fin + 1; continue

            # Identificador: -[A-Z][a-z]+[0-9]*
            if c == '-' and pos+1 < n and linea[pos+1].isupper():
                m = re.match(r'-[A-Z][a-z]+[0-9]*', linea[pos:])
                if m:
                    tokens.append((m.group(), num_linea))
                    pos += len(m.group()); continue

            # Número real
            m = re.match(r'\d+\.\d+', linea[pos:])
            if m:
                tokens.append((m.group(), num_linea))
                pos += len(m.group()); continue

            # Número entero
            m = re.match(r'\d+', linea[pos:])
            if m:
                tokens.append((m.group(), num_linea))
                pos += len(m.group()); continue

            # Operadores de 2 chars
            two = linea[pos:pos+2]
            if two in ('>=', '<=', '!=', '==', '&&', '||'):
                tokens.append((two, num_linea))
                pos += 2; continue

            # '-' aritmético
            if c == '-':
                tokens.append(('-', num_linea))
                pos += 1; continue

            # 1 char operador / misceláneo
            if c in set('+*/%><=(){ },;!'):
                tokens.append((c, num_linea))
                pos += 1; continue

            # Palabra (tipo, reservada, nombre sin guión)
            m = re.match(r'[A-Za-z_][A-Za-z0-9_]*', linea[pos:])
            if m:
                tokens.append((m.group(), num_linea))
                pos += len(m.group()); continue

            tokens.append((c, num_linea))
            pos += 1
    return tokens


def clasificar_token(lex):
    if lex in TIPOS_DATO:            return 'TIPO_DATO'
    if lex == 'for':                 return 'PALABRA_RESERVADA'
    if lex == 'while':               return 'PALABRA_RESERVADA'
    if lex == 'return':              return 'RETORNO'
    if RE_IDENTIFICADOR.match(lex):  return 'IDENTIFICADOR'
    if RE_CADENA.match(lex):         return 'CONSTANTE_CADENA'
    if RE_REAL.match(lex):           return 'CONSTANTE_REAL'
    if RE_ENTERO.match(lex):         return 'CONSTANTE_ENTERA'
    if lex == '=':                   return 'OP_ASIGNACION'
    if lex in OPERADORES_ARIT or lex == '-': return 'OP_ARITMETICO'
    if lex in OPERADORES_REL:        return 'OP_RELACIONAL'
    if lex in OPERADORES_LOG:        return 'OP_LOGICO'
    if lex in MISCELANEOS:           return 'MISCELANEO'
    return 'DESCONOCIDO'


# ══════════════════════════════════════════════════════════════════════
#  ANALIZADOR SEMÁNTICO
# ══════════════════════════════════════════════════════════════════════
def analizar(codigo):
    toks       = tokenizar(codigo)
    tabla_sim  = {}
    tabla_func = {}
    tabla_err  = []
    cnt        = [0]
    vistos     = set()

    # Pase 1: funciones definidas
    funciones = {}
    i = 0
    while i < len(toks):
        lex, ln = toks[i]
        if lex in TIPOS_DATO:
            j = i + 1
            while j < len(toks) and toks[j][0] not in (';', '{'):
                v, _ = toks[j]
                if RE_IDENTIFICADOR.match(v) and j+1<len(toks) and toks[j+1][0]=='(':
                    funciones[v] = lex
                j += 1
        i += 1

    # Pase 2: variables declaradas + duplicados
    all_decls = {}
    # Recopilar parámetros con su tipo para tabla de símbolos y verificación
    params_globales = set()
    params_tipo = {}   # param → tipo declarado en el encabezado de la función
    _pi = 0
    while _pi < len(toks):
        _lex, _ln = toks[_pi]
        if _lex in TIPOS_DATO and _pi+1 < len(toks):
            _j = _pi + 1
            while _j < len(toks) and toks[_j][0] not in (';', '{'):
                _v, _ = toks[_j]
                if RE_IDENTIFICADOR.match(_v) and _j+1 < len(toks) and toks[_j+1][0] == '(':
                    # Es función — recopilar sus parámetros
                    _k = _j + 2
                    while _k < len(toks) and toks[_k][0] != ')':
                        if toks[_k][0] in TIPOS_DATO:
                            tipo_param = toks[_k][0]
                            if _k+1 < len(toks) and RE_IDENTIFICADOR.match(toks[_k+1][0]):
                                nombre_param = toks[_k+1][0]
                                params_globales.add(nombre_param)
                                params_tipo[nombre_param] = tipo_param
                        _k += 1
                _j += 1
        _pi += 1

    i = 0
    while i < len(toks):
        lex, ln = toks[i]
        if lex in TIPOS_DATO:
            j = i + 1
            while j < len(toks) and toks[j][0] not in (';', '{'):
                v, vln = toks[j]
                if RE_IDENTIFICADOR.match(v):
                    es_func  = j+1<len(toks) and toks[j+1][0]=='('
                    es_param = v in params_globales
                    if not es_func and not es_param:
                        if v in all_decls:
                            key = (v, vln)
                            if key not in vistos:
                                vistos.add(key)
                                cnt[0] += 1
                                tabla_err.append((f'ES{cnt[0]}', v, vln, 'Declaración duplicada'))
                        else:
                            all_decls[v] = (lex, ln)
                j += 1
        i += 1

    todas_vars = {k: v for k,(v,_) in all_decls.items()}
    # Incluir parámetros en todas_vars para validación semántica
    for p, t in params_tipo.items():
        if p not in todas_vars:
            todas_vars[p] = t

    # Tabla de símbolos
    for lex, _ in toks:
        if lex in tabla_sim: continue
        if lex in TIPOS_DATO:               tabla_sim[lex] = ''
        elif lex in PALABRAS_RES:           tabla_sim[lex] = ''
        elif RE_IDENTIFICADOR.match(lex):
            if lex in funciones:            tabla_sim[lex] = funciones[lex]
            elif lex in todas_vars:         tabla_sim[lex] = todas_vars[lex]
            else:                           tabla_sim[lex] = ''
        elif tipo_constante(lex):           tabla_sim[lex] = tipo_constante(lex)
        else:                               tabla_sim[lex] = ''

    # Tabla de funciones
    tabla_func.update(funciones)
    for lex, _ in toks:
        if lex == 'return' and 'return' not in tabla_func:
            tabla_func['return'] = ''

    # Pase 3: errores semánticos
    i = 0
    while i < len(toks):
        lex, ln = toks[i]

        # Variable/función indefinida
        if RE_IDENTIFICADOR.match(lex) and lex not in PALABRAS_RES:
            es_def  = i>0 and toks[i-1][0] in TIPOS_DATO and i+1<len(toks) and toks[i+1][0]=='('
            es_call = i+1<len(toks) and toks[i+1][0]=='('
            if es_def:
                pass
            elif es_call:
                if lex not in funciones:
                    key = (lex, ln)
                    if key not in vistos:
                        vistos.add(key)
                        cnt[0] += 1
                        tabla_err.append((f'ES{cnt[0]}', lex, ln, 'Función indefinida'))
                        if lex not in tabla_func:
                            tabla_func[lex] = ''
            else:
                if lex not in todas_vars and lex not in funciones:
                    key = (lex, ln)
                    if key not in vistos:
                        vistos.add(key)
                        cnt[0] += 1
                        tabla_err.append((f'ES{cnt[0]}', lex, ln, 'Variable indefinida'))

        # Incompatibilidad de tipos
        if lex == '=' and i > 0:
            lhs = toks[i-1][0]
            lhs_tipo = todas_vars.get(lhs) or funciones.get(lhs)
            if lhs_tipo:
                j = i + 1
                while j < len(toks) and toks[j][0] != ';':
                    rlex, rln = toks[j]
                    rhs_tipo = None
                    if RE_IDENTIFICADOR.match(rlex):
                        rhs_tipo = todas_vars.get(rlex) or funciones.get(rlex)
                    else:
                        rhs_tipo = tipo_constante(rlex)
                    if rhs_tipo and rhs_tipo != lhs_tipo:
                        key = (rlex, rln)
                        if key not in vistos:
                            vistos.add(key)
                            cnt[0] += 1
                            tabla_err.append((f'ES{cnt[0]}', rlex, rln,
                                              f'Incompatibilidad de tipos, {lhs_tipo}'))
                    j += 1
        i += 1

    return tabla_sim, tabla_func, tabla_err

def generar_triplo(codigo):

    toks = tokenizar(codigo)
    triplo = []        # lista de [dato_objeto, dato_fuente, operador]
    temp_count = [1]   # contador de temporales T1, T2, ...

    def nueva_fila(obj, fuente, op):
        triplo.append([str(obj), str(fuente), str(op)])

    def num_siguiente():
        return len(triplo) + 1

    def idx_actual():
        return len(triplo) - 1

    def parchear(idx, campo, valor):
        if 0 <= idx < len(triplo):
            triplo[idx][campo] = str(valor)

    def nuevo_temp():
        t = f'T{temp_count[0]}'
        temp_count[0] += 1
        return t

    # ── Identificar funciones definidas (para manejar JMPs) ──────────
    funciones_def = {}   # nombre_func → índice (1-based) de su primera instrucción
    funciones_jmp = {}   # nombre_func → índice (0-based) del JMP que la salta

    # ── Variables de parámetros por función ──────────────────────────
    params_por_func = {}  # nombre_func → lista de parámetros

    # ── Pre-escaneo para conocer las funciones y sus parámetros ──────
    i = 0
    while i < len(toks):
        lex, ln = toks[i]
        if lex in TIPOS_DATO and i+1 < len(toks):
            j = i + 1
            while j < len(toks) and toks[j][0] not in (';', '{'):
                v, _ = toks[j]
                if RE_IDENTIFICADOR.match(v) and j+1 < len(toks) and toks[j+1][0] == '(':
                    # Es definición de función — recopilar parámetros
                    params = []
                    k = j + 2  # saltar '('
                    while k < len(toks) and toks[k][0] != ')':
                        if toks[k][0] in TIPOS_DATO:
                            if k+1 < len(toks) and RE_IDENTIFICADOR.match(toks[k+1][0]):
                                params.append(toks[k+1][0])
                        k += 1
                    funciones_def[v] = None  # se llenará cuando se procese
                    params_por_func[v] = params
                j += 1
        i += 1

    # ══════════════════════════════════════════════════════════════════
    #  FUNCIÓN AUXILIAR: parsear expresión aritmética → triplo posfijo
    #  Retorna el nombre del temporal (o variable) que contiene el resultado
    # ══════════════════════════════════════════════════════════════════
    def parsear_expr(tokens_expr):

        if not tokens_expr:
            return ''

        # Si es un solo término (constante o variable)
        if len(tokens_expr) == 1:
            return tokens_expr[0]

        # Convertir la expresión a posfijo (Shunting-Yard) con jerarquía
        precedencia = {'+': 1, '-': 1, '*': 2, '/': 2, '%': 2}

        def shunting_yard(expr_toks):
            salida = []
            pila   = []
            for t in expr_toks:
                if t == '(':
                    pila.append(t)
                elif t == ')':
                    while pila and pila[-1] != '(':
                        salida.append(pila.pop())
                    if pila: pila.pop()  # quitar '('
                elif t in precedencia:
                    while (pila and pila[-1] != '(' and
                           pila[-1] in precedencia and
                           precedencia[pila[-1]] >= precedencia[t]):
                        salida.append(pila.pop())
                    pila.append(t)
                else:
                    salida.append(t)
            while pila:
                salida.append(pila.pop())
            return salida

        posfijo = shunting_yard(tokens_expr)

        # Evaluar el posfijo generando filas del triplo
        pila_eval = []
        for tok in posfijo:
            if tok in precedencia:
                if len(pila_eval) < 2:
                    continue
                op2 = pila_eval.pop()
                op1 = pila_eval.pop()
                # Primera vez: asignar op1 al temporal, luego operar
                t = nuevo_temp()
                nueva_fila(t, op1, '=')
                nueva_fila(t, op2, tok)
                pila_eval.append(t)
            else:
                pila_eval.append(tok)

        return pila_eval[0] if pila_eval else ''

    # ══════════════════════════════════════════════════════════════════
    #  PROCESADOR PRINCIPAL
    #  Recorre los tokens y despacha según la construcción
    # ══════════════════════════════════════════════════════════════════
    i = 0
    n = len(toks)

    while i < n:
        lex, ln = toks[i]

        # ── Declaración de tipo (sin asignación inmediata) ────────────
        if lex in TIPOS_DATO:
            # Verificar si es definición de función
            j = i + 1
            es_func_def = False
            while j < n and toks[j][0] not in (';', '{'):
                v, _ = toks[j]
                if RE_IDENTIFICADOR.match(v) and j+1 < n and toks[j+1][0] == '(':
                    es_func_def = True
                    nombre_func = v
                    break
                j += 1

            if es_func_def:
                # Registrar el JMP que salta el cuerpo de la función
                # (el destino se parcheará al encontrar la llave de cierre)
                nueva_fila('', '', 'JMP')
                idx_jmp_salta_func = idx_actual()

                # Avanzar hasta la '{' de apertura del cuerpo
                while i < n and toks[i][0] != '{':
                    i += 1
                i += 1  # saltar '{'

                # Registrar inicio de función (la siguiente fila que se agregue)
                funciones_def[nombre_func] = num_siguiente()
                # Parchear el JMP de salto con el destino: después del cuerpo
                # (aún no sabemos dónde termina, se guardará para parchear al cerrar)
                funciones_jmp[nombre_func + '_skip'] = idx_jmp_salta_func

                # Procesar cuerpo de la función
                depth = 1
                while i < n and depth > 0:
                    flex, fln = toks[i]

                    if flex == '{':
                        depth += 1; i += 1; continue
                    if flex == '}':
                        depth -= 1
                        if depth == 0:
                            # JMP de retorno (destino se parcheará cuando se invoque la función)
                            nueva_fila('', '', 'JMP')
                            funciones_jmp[nombre_func + '_ret'] = idx_actual()
                            # Parchear el JMP que salta el cuerpo → apunta a la instrucción DESPUÉS del JMP de retorno
                            destino_despues_func = num_siguiente()
                            skip_idx = funciones_jmp.get(nombre_func + '_skip')
                            if skip_idx is not None:
                                parchear(skip_idx, 0, destino_despues_func)
                            i += 1; break
                        i += 1; continue

                    if flex in TIPOS_DATO:
                        # Declaración dentro de función, saltar
                        while i < n and toks[i][0] != ';':
                            i += 1
                        i += 1; continue

                    if flex == 'return':
                        # return <expr>;  → guardar la variable de retorno para usarla al invocar
                        i += 1
                        expr_toks = []
                        while i < n and toks[i][0] != ';':
                            expr_toks.append(toks[i][0])
                            i += 1
                        if expr_toks:
                            var_ret = expr_toks[0] if len(expr_toks) == 1 else parsear_expr(expr_toks)
                            # Almacenar la variable de retorno para la llamada
                            funciones_jmp[nombre_func + '_var_ret'] = var_ret
                        i += 1; continue

                    if flex == 'for':
                        i = _procesar_for(toks, i, nueva_fila, parchear, num_siguiente,
                                          idx_actual, nuevo_temp, parsear_expr)
                        continue

                    if flex == 'while':
                        i = _procesar_while(toks, i, nueva_fila, parchear, num_siguiente,
                                            idx_actual, nuevo_temp, parsear_expr)
                        continue

                    # Asignación dentro del cuerpo
                    if RE_IDENTIFICADOR.match(flex):
                        # var = expr ;
                        if i+1 < n and toks[i+1][0] == '=':
                            lhs = flex
                            i += 2  # saltar var y '='
                            expr_toks = []
                            while i < n and toks[i][0] != ';':
                                expr_toks.append(toks[i][0])
                                i += 1
                            _generar_asignacion(lhs, expr_toks, nueva_fila, parsear_expr)
                            i += 1; continue

                    i += 1
                continue  # end is_func_def

            else:
                # Declaración simple: puede incluir asignación  var = expr ;
                j = i + 1
                while j < n and toks[j][0] != ';':
                    v, _ = toks[j]
                    if RE_IDENTIFICADOR.match(v) and j+1 < n and toks[j+1][0] == '=':
                        lhs = v
                        k = j + 2
                        expr_toks = []
                        while k < n and toks[k][0] not in (';', ','):
                            expr_toks.append(toks[k][0])
                            k += 1
                        _generar_asignacion(lhs, expr_toks, nueva_fila, parsear_expr)
                    j += 1
                # Avanzar al ';'
                while i < n and toks[i][0] != ';':
                    i += 1
                i += 1
                continue

        # ── Instrucción for ───────────────────────────────────────────
        if lex == 'for':
            i = _procesar_for(toks, i, nueva_fila, parchear, num_siguiente,
                              idx_actual, nuevo_temp, parsear_expr)
            continue

        # ── Instrucción while ─────────────────────────────────────────
        if lex == 'while':
            i = _procesar_while(toks, i, nueva_fila, parchear, num_siguiente,
                                idx_actual, nuevo_temp, parsear_expr)
            continue

        # ── Asignación  var = expr ; ──────────────────────────────────
        if RE_IDENTIFICADOR.match(lex):
            es_call = i+1 < n and toks[i+1][0] == '('

            if es_call:
                # Llamada a función sin asignación: omitir (o con asignación gestionada abajo)
                i += 1; continue

            if i+1 < n and toks[i+1][0] == '=':
                # Puede ser  var = func(...);  o  var = expr;
                lhs = lex
                # Buscar si hay llamada a función en el RHS
                k = i + 2
                expr_toks = []
                while k < n and toks[k][0] != ';':
                    expr_toks.append(toks[k][0])
                    k += 1

                # Detectar patrón: expr_toks es [nombre_func, '(', args..., ')']
                if (len(expr_toks) >= 2 and
                        RE_IDENTIFICADOR.match(expr_toks[0]) and
                        expr_toks[1] == '('):
                    nombre_func_call = expr_toks[0]
                    # Extraer argumentos
                    args = []
                    m = 2
                    while m < len(expr_toks) and expr_toks[m] != ')':
                        if expr_toks[m] not in (',',):
                            args.append(expr_toks[m])
                        m += 1
                    _generar_llamada_funcion(
                        lhs, nombre_func_call, args,
                        params_por_func.get(nombre_func_call, []),
                        funciones_def, funciones_jmp,
                        nueva_fila, parchear, num_siguiente, idx_actual)
                else:
                    _generar_asignacion(lhs, expr_toks, nueva_fila, parsear_expr)
                i = k + 1
                continue

        i += 1

    # ── Parchear JMPs de retorno de funciones ─────────────────────────
    # Buscar destinos post-función (instrucción inmediatamente después del cuerpo)
    for nombre_func in list(funciones_def.keys()):
        ret_key = nombre_func + '_ret'
        if ret_key in funciones_jmp:
            # Buscar el JMP de llamada para saber el destino de retorno
            # El destino del JMP de return apunta a la instrucción donde se recoge el return
            # (ya fue parcheado en _generar_llamada_funcion)
            pass

    # ── Numerar las filas (1-based, con 0.5 especial para for) ────────
    resultado = []
    for idx, fila in enumerate(triplo):
        resultado.append((idx + 1, fila[0], fila[1], fila[2]))

    return resultado


# ══════════════════════════════════════════════════════════════════════
#  AUXILIAR: generar asignación simple  lhs = expr
# ══════════════════════════════════════════════════════════════════════
def _generar_asignacion(lhs, expr_toks, nueva_fila, parsear_expr):
    """
    Genera el triplo para:  lhs = expr_toks
    Regla:  T1 = primer_operando,  T1 op siguiente_operando, ...,  lhs T1 =
    """
    if not expr_toks:
        return

    # Expresión de un solo término
    if len(expr_toks) == 1:
        nueva_fila('T1', expr_toks[0], '=')
        nueva_fila(lhs, 'T1', '=')
        return

    # Expresión compuesta: generar operaciones intermedias
    res = parsear_expr(expr_toks)
    nueva_fila(lhs, res, '=')

def _procesar_for(toks, i, nueva_fila, parchear, num_siguiente,
                  idx_actual, nuevo_temp, parsear_expr):

    n = len(toks)
    i += 1  # saltar 'for'
    if i < n and toks[i][0] == '(':
        i += 1  # saltar '('

    # ── Sección 1: valor inicial  (var = expr) ────────────────────────
    # Recopilar hasta el primer ';'
    init_lhs = ''
    init_expr = []
    if i < n and RE_IDENTIFICADOR.match(toks[i][0]):
        init_lhs = toks[i][0]
        i += 1
        if i < n and toks[i][0] == '=':
            i += 1
        while i < n and toks[i][0] != ';':
            init_expr.append(toks[i][0])
            i += 1
        i += 1  # saltar ';'

    # Generar valor inicial con numeración especial
    # Se usa T1 para el temporal del valor inicial
    if init_lhs and init_expr:
        val = init_expr[0] if len(init_expr) == 1 else init_expr[0]
        nueva_fila('T1', val, '=')
        nueva_fila(init_lhs, 'T1', '=')

    # ── Sección 2: condición ──────────────────────────────────────────
    # Recopilar hasta el segundo ';'
    cond_toks = []
    while i < n and toks[i][0] != ';':
        cond_toks.append(toks[i][0])
        i += 1
    i += 1  # saltar ';'

    # Registrar el número de la fila de inicio de la condición
    nro_inicio_cond = num_siguiente()

    # Generar condición (puede ser simple o compuesta con && / ||)
    idx_true_rows, idx_false_rows = _generar_condicion(
        cond_toks, nueva_fila, parchear, num_siguiente, idx_actual)

    # ── Sección 3: intervalo ──────────────────────────────────────────
    # Recopilar hasta ')'
    inc_toks = []
    while i < n and toks[i][0] != ')':
        inc_toks.append(toks[i][0])
        i += 1
    i += 1  # saltar ')'

    # ── Sección 4: cuerpo del for ─────────────────────────────────────
    # Saltar hasta '{'
    while i < n and toks[i][0] != '{':
        i += 1
    i += 1  # saltar '{'

    # Parchear TRUE → inicio del cuerpo (siguiente fila)
    nro_cuerpo = num_siguiente()
    for idx_r in idx_true_rows:
        parchear(idx_r, 0, nro_cuerpo)  # dato_objeto = nro destino

    # Procesar cuerpo
    depth = 1
    while i < n and depth > 0:
        flex, fln = toks[i]
        if flex == '{':
            depth += 1; i += 1; continue
        if flex == '}':
            depth -= 1
            if depth == 0:
                i += 1; break
            i += 1; continue

        if flex in TIPOS_DATO:
            while i < n and toks[i][0] != ';':
                i += 1
            i += 1; continue

        if RE_IDENTIFICADOR.match(flex) and i+1 < n and toks[i+1][0] == '=':
            lhs = flex
            i += 2
            expr_toks = []
            while i < n and toks[i][0] != ';':
                expr_toks.append(toks[i][0])
                i += 1
            _generar_asignacion(lhs, expr_toks, nueva_fila, parsear_expr)
            i += 1; continue

        if flex == 'while':
            i = _procesar_while(toks, i, nueva_fila, parchear, num_siguiente,
                                idx_actual, nuevo_temp, parsear_expr)
            continue

        i += 1

    # ── Sección 5: intervalo / incremento ────────────────────────────
    # Parsear el incremento guardado en inc_toks
    # Formato típico: var = var + 1  o  var++
    if inc_toks:
        _generar_incremento(inc_toks, nueva_fila, parsear_expr)

    # JMP de vuelta a la condición
    nueva_fila(nro_inicio_cond, '', 'JMP')

    # Parchear FALSE → instrucción después del for
    nro_fin = num_siguiente()
    for idx_r in idx_false_rows:
        parchear(idx_r, 0, nro_fin)  # dato_objeto = nro destino

    return i

def _procesar_while(toks, i, nueva_fila, parchear, num_siguiente,
                    idx_actual, nuevo_temp, parsear_expr):

    n = len(toks)
    i += 1  # saltar 'while'
    if i < n and toks[i][0] == '(':
        i += 1  # saltar '('

    # ── Condición ────────────────────────────────────────────────────
    cond_toks = []
    while i < n and toks[i][0] != ')':
        cond_toks.append(toks[i][0])
        i += 1
    i += 1  # saltar ')'

    # El número de la primera fila de la condición es el destino del JMP de retorno
    nro_inicio_cond = num_siguiente()

    idx_true_rows, idx_false_rows = _generar_condicion(
        cond_toks, nueva_fila, parchear, num_siguiente, idx_actual)

    # ── Cuerpo ───────────────────────────────────────────────────────
    while i < n and toks[i][0] != '{':
        i += 1
    i += 1  # saltar '{'

    # Parchear TRUE → inicio del cuerpo
    nro_cuerpo = num_siguiente()
    for idx_r in idx_true_rows:
        parchear(idx_r, 0, nro_cuerpo)

    depth = 1
    while i < n and depth > 0:
        flex, fln = toks[i]
        if flex == '{':
            depth += 1; i += 1; continue
        if flex == '}':
            depth -= 1
            if depth == 0:
                i += 1; break
            i += 1; continue

        if flex in TIPOS_DATO:
            while i < n and toks[i][0] != ';':
                i += 1
            i += 1; continue

        if RE_IDENTIFICADOR.match(flex) and i+1 < n and toks[i+1][0] == '=':
            lhs = flex
            i += 2
            expr_toks = []
            while i < n and toks[i][0] != ';':
                expr_toks.append(toks[i][0])
                i += 1
            _generar_asignacion(lhs, expr_toks, nueva_fila, parsear_expr)
            i += 1; continue

        if flex == 'for':
            i = _procesar_for(toks, i, nueva_fila, parchear, num_siguiente,
                              idx_actual, nuevo_temp, parsear_expr)
            continue

        if flex == 'while':
            i = _procesar_while(toks, i, nueva_fila, parchear, num_siguiente,
                                idx_actual, nuevo_temp, parsear_expr)
            continue

        i += 1

    # ── JMP de retorno a la condición ────────────────────────────────
    nueva_fila(nro_inicio_cond, '', 'JMP')

    # ── Parchear FALSE → instrucción después del while ───────────────
    nro_fin = num_siguiente()
    for idx_r in idx_false_rows:
        parchear(idx_r, 0, nro_fin)

    return i


def _generar_incremento(inc_toks, nueva_fila, parsear_expr):
    """Genera el triplo para el incremento del for: var = var + paso."""
    if not inc_toks:
        return
    # Caso: var = expr
    if len(inc_toks) >= 3 and RE_IDENTIFICADOR.match(inc_toks[0]) and inc_toks[1] == '=':
        lhs = inc_toks[0]
        expr = inc_toks[2:]
        _generar_asignacion(lhs, expr, nueva_fila, parsear_expr)
    # Caso: var++  (tokenizado como [var, '+', '+'] o [var, '+'])
    elif (len(inc_toks) >= 2 and RE_IDENTIFICADOR.match(inc_toks[0])
          and all(t == '+' for t in inc_toks[1:])):
        var = inc_toks[0]
        _generar_asignacion(var, [var, '+', '1'], nueva_fila, parsear_expr)
    # Caso: var--
    elif (len(inc_toks) >= 2 and RE_IDENTIFICADOR.match(inc_toks[0])
          and all(t == '-' for t in inc_toks[1:])):
        var = inc_toks[0]
        _generar_asignacion(var, [var, '-', '1'], nueva_fila, parsear_expr)


# ══════════════════════════════════════════════════════════════════════
#  AUXILIAR: generar condición relacional / lógica
#
#  Retorna:
#    idx_true_rows  → lista de índices (0-based) de filas TRUE (para parchear destino)
#    idx_false_rows → lista de índices (0-based) de filas FALSE
# ══════════════════════════════════════════════════════════════════════
def _generar_condicion(cond_toks, nueva_fila, parchear, num_siguiente, idx_actual):

    # Separar por operador lógico
    partes = []
    operador_logico = None
    parte_actual = []

    for tok in cond_toks:
        if tok in ('&&', '||'):
            partes.append(parte_actual)
            parte_actual = []
            operador_logico = tok
        else:
            parte_actual.append(tok)
    partes.append(parte_actual)

    if len(partes) == 1:
        # Condición simple
        return _generar_cond_simple(partes[0], nueva_fila, idx_actual)

    # Condición compuesta
    all_true  = []
    all_false = []

    if operador_logico == '&&':
        # AND: si op1 es TRUE → evaluar op2; si FALSE → salir
        t1, f1 = _generar_cond_simple(partes[0], nueva_fila, idx_actual)
        # Los TRUE de op1 deben apuntar al inicio de op2 (se parchea abajo)
        nro_op2 = num_siguiente()
        for idx_r in t1:
            parchear(idx_r, 0, nro_op2)

        t2, f2 = _generar_cond_simple(partes[1], nueva_fila, idx_actual)
        # Los TRUE de op2 → cuerpo (retornar para parchear desde fuera)
        all_true  = t2
        # Todos los FALSE → salida
        all_false = f1 + f2

    else:  # OR
        # OR: si op1 es TRUE → cuerpo; si FALSE → evaluar op2
        t1, f1 = _generar_cond_simple(partes[0], nueva_fila, idx_actual)
        # Los FALSE de op1 apuntan al inicio de op2
        nro_op2 = num_siguiente()
        for idx_r in f1:
            parchear(idx_r, 0, nro_op2)

        t2, f2 = _generar_cond_simple(partes[1], nueva_fila, idx_actual)
        # Ambos TRUE apuntan al cuerpo
        all_true  = t1 + t2
        all_false = f2

    return all_true, all_false


def _generar_cond_simple(parte, nueva_fila, idx_actual):

    if not parte:
        return [], []

    # Identificar el operador relacional
    op_rel = None
    op_idx = -1
    for k, t in enumerate(parte):
        if t in OPERADORES_REL:
            op_rel = t
            op_idx = k
            break

    if op_rel is None or op_idx == 0:
        return [], []

    izq = parte[:op_idx]
    der = parte[op_idx+1:]

    # Generar filas
    val_izq = izq[0] if len(izq) == 1 else izq[0]
    val_der = der[0] if len(der) == 1 else der[0]

    nueva_fila('T1', val_izq, '=')
    nueva_fila('T1', val_der, op_rel)

    # Fila TRUE: dato_objeto se rellena después (destino = inicio cuerpo)
    nueva_fila('', 'true', '')
    idx_true = idx_actual()

    # Fila FALSE: dato_objeto se rellena después (destino = después del cuerpo)
    nueva_fila('', 'false', '')
    idx_false = idx_actual()

    return [idx_true], [idx_false]


# ══════════════════════════════════════════════════════════════════════
#  AUXILIAR: generar llamada a función
# ══════════════════════════════════════════════════════════════════════
def _generar_llamada_funcion(lhs, nombre_func, args, params,
                              funciones_def, funciones_jmp,
                              nueva_fila, parchear, num_siguiente, idx_actual):

    # 1. Asignar argumentos a parámetros
    for arg, param in zip(args, params):
        nueva_fila('T1', arg, '=')
        nueva_fila(param, 'T1', '=')

    # 2. JMP a la función (destino = primera instrucción de la función)
    if nombre_func in funciones_def and funciones_def[nombre_func] is not None:
        nueva_fila(funciones_def[nombre_func], '', 'JMP')
    else:
        nueva_fila('', '', 'JMP')
        # Guardar para parchear después si se necesita

    # 3. Instrucción de retorno: usar la variable real que guarda el return
    #    En el PDF: T1 = r1 (var de retorno), i3 = T1
    var_ret_real = funciones_jmp.get(nombre_func + '_var_ret', 'T_ret')
    nueva_fila('T1', var_ret_real, '=')
    nueva_fila(lhs, 'T1', '=')

    # Parchear el JMP de retorno de la función para que apunte a la instrucción
    # que recoge el valor (la que acabamos de agregar - 2 posiciones atrás)
    ret_key = nombre_func + '_ret'
    if ret_key in funciones_jmp:
        destino_ret = num_siguiente() - 2  # fila del T1 = T_ret
        parchear(funciones_jmp[ret_key], 0, destino_ret)

def optimizar_resultado_no_usado(triplo):

    RE_TEMP = re.compile(r'^T\d+$')

    filas = [list(f) for f in triplo]
    eliminadas_nros = []

    changed = True
    while changed:
        changed = False
        nueva_lista = []

        # Todos los valores que aparecen como Dato Fuente en el triplo actual
        todos_como_fuente = set()
        for fp in filas:
            _, obj_p, fuente_p, op_p = fp
            if fuente_p and fuente_p not in ('true', 'false', ''):
                todos_como_fuente.add(fuente_p)

        # Proteger temporales que alimentan condiciones (resultado de comparación)
        protegidos = set()
        for idx_p, fp in enumerate(filas):
            _, obj_p, fuente_p, op_p = fp
            es_rel = op_p in ('>', '<', '>=', '<=', '==', '!=')
            if es_rel:
                ventana = filas[idx_p+1: idx_p+4]
                hay_cond = any(f[2] in ('true', 'false') for f in ventana)
                if hay_cond:
                    protegidos.add(str(obj_p))
                if idx_p > 0:
                    protegidos.add(str(filas[idx_p-1][1]))

        for idx_f, fila in enumerate(filas):
            nro, obj, fuente, op = fila
            es_control = (op == 'JMP') or (fuente in ('true', 'false'))
            if es_control:
                nueva_lista.append(fila); continue

            es_temp = RE_TEMP.match(str(obj))
            es_var  = RE_IDENTIFICADOR.match(str(obj))

            if not (es_temp or es_var):
                nueva_lista.append(fila); continue

            filas_post = filas[idx_f+1:]
            usado_como_fuente = obj in todos_como_fuente

            if es_temp and not usado_como_fuente:
                # No eliminar si está protegido (alimenta una condición relacional)
                if str(obj) in protegidos:
                    nueva_lista.append(fila); continue
                # Temporal nunca usado como fuente en todo el triplo → eliminar
                eliminadas_nros.append(nro)
                changed = True
                continue

            if es_var and not usado_como_fuente:
                # Variable de usuario que nunca aparece como fuente en todo el triplo
                # (exactamente el caso del PDF: K = j+2, K nunca aparece en fuente)
                if str(obj) in protegidos:
                    nueva_lista.append(fila); continue
                eliminadas_nros.append(nro)
                changed = True
                continue

            nueva_lista.append(fila)
        filas = nueva_lista

    # ── Renumerar y actualizar referencias ───────────────────────────
    mapa = {}
    for nuevo_idx, fila in enumerate(filas, 1):
        mapa[fila[0]] = nuevo_idx

    triplo_opt = []
    for nuevo_idx, fila in enumerate(filas, 1):
        nro, obj, fuente, op = fila
        nuevo_obj = obj
        try:
            ref = int(obj)
            if ref in mapa:
                nuevo_obj = str(mapa[ref])
            else:
                candidato = ref
                max_key = max(mapa.keys(), default=ref)
                while candidato not in mapa and candidato <= max_key:
                    candidato += 1
                nuevo_obj = str(mapa.get(candidato, nuevo_idx + 1))
        except (ValueError, TypeError):
            pass
        triplo_opt.append((nuevo_idx, nuevo_obj, fuente, op))

    return triplo_opt, eliminadas_nros

def optimizar_mirilla(codigo):

    reemplazos = []
    MAX_ITER = 10   # evitar bucle infinito si hay cadenas largas de puentes

    for _ in range(MAX_ITER):
        toks = tokenizar(codigo)
        n = len(toks)

        # ── Detectar funciones puente ─────────────────────────────────
        # Escanear todas las definiciones de función
        puente_encontrado = None

        i = 0
        while i < n:
            lex, ln = toks[i]
            # Buscar: TIPO NombreFunc ( [params] ) {
            if lex in TIPOS_DATO:
                j = i + 1
                while j < n and toks[j][0] not in (';', '{'):
                    v, _ = toks[j]
                    if RE_IDENTIFICADOR.match(v) and j+1 < n and toks[j+1][0] == '(':
                        nombre_func = v
                        # Encontrar la llave de apertura
                        k = j + 1
                        while k < n and toks[k][0] != '{':
                            k += 1
                        if k >= n:
                            j += 1; continue
                        # Extraer el cuerpo entre { }
                        inicio_cuerpo = k + 1
                        depth = 1
                        k += 1
                        while k < n and depth > 0:
                            if toks[k][0] == '{': depth += 1
                            elif toks[k][0] == '}': depth -= 1
                            k += 1
                        fin_cuerpo = k - 1   # índice del '}'
                        cuerpo_toks = [t[0] for t in toks[inicio_cuerpo:fin_cuerpo]]

                        # Filtrar tokens vacíos/misceláneos irrelevantes
                        cuerpo_sig = [t for t in cuerpo_toks
                                      if t not in (';', ',', '(', ')') and t not in TIPOS_DATO]

                        # Patrón 1: var = OtraFunc() ; return var ;
                        # cuerpo_sig ≈ [var, '=', OtraFunc, var]  (sin ';','(',')')
                        # Patrón 2: return OtraFunc() ;
                        # cuerpo_sig ≈ ['return', OtraFunc]

                        func_destino = None

                        # Patrón 1: IDENT = IDENT IDENT (var = OtraFunc ; return var)
                        if (len(cuerpo_sig) == 4
                                and RE_IDENTIFICADOR.match(cuerpo_sig[0])
                                and cuerpo_sig[1] == '='
                                and RE_IDENTIFICADOR.match(cuerpo_sig[2])
                                and cuerpo_sig[3] == 'return'   # viene del split sin ;
                                ):
                            # El return puede venir antes o después según orden de tokens
                            pass

                        # Re-analizar con la secuencia real de tokens del cuerpo
                        # (incluyendo los ';')
                        cuerpo_real = [t[0] for t in toks[inicio_cuerpo:fin_cuerpo]]

                        # Eliminar espacios lógicos y detectar el patrón
                        # Instrucciones del cuerpo separadas por ';'
                        instrucciones = []
                        instr_actual = []
                        for tok in cuerpo_real:
                            if tok == ';':
                                if instr_actual:
                                    instrucciones.append(instr_actual)
                                    instr_actual = []
                            else:
                                instr_actual.append(tok)
                        if instr_actual:
                            instrucciones.append(instr_actual)

                        # Ignorar declaraciones (primer token es TIPO_DATO)
                        instrucciones = [ins for ins in instrucciones
                                         if ins and ins[0] not in TIPOS_DATO]

                        # Patrón 1: exactamente 2 instrucciones
                        #   [var, =, OtraFunc, (, [args], )]  y  [return, var]
                        if len(instrucciones) == 2:
                            ins1, ins2 = instrucciones
                            es_asig = (len(ins1) >= 4
                                       and RE_IDENTIFICADOR.match(ins1[0])
                                       and ins1[1] == '='
                                       and RE_IDENTIFICADOR.match(ins1[2])
                                       and '(' in ins1)
                            es_ret  = (len(ins2) == 2
                                       and ins2[0] == 'return'
                                       and RE_IDENTIFICADOR.match(ins2[1]))
                            if es_asig and es_ret:
                                var_ret  = ins2[1]
                                var_asig = ins1[0]
                                if var_ret == var_asig:
                                    func_destino = ins1[2]

                        # Patrón 2: exactamente 1 instrucción
                        #   [return, OtraFunc, (, [args], )]
                        if len(instrucciones) == 1:
                            ins = instrucciones[0]
                            if (len(ins) >= 3
                                    and ins[0] == 'return'
                                    and RE_IDENTIFICADOR.match(ins[1])
                                    and '(' in ins):
                                func_destino = ins[1]

                        if func_destino and func_destino != nombre_func:
                            puente_encontrado = {
                                'nombre':   nombre_func,
                                'destino':  func_destino,
                                'tok_inicio': i,          # inicio de TIPO NombreFunc...
                                'tok_fin':    fin_cuerpo, # índice del '}'
                            }
                            break
                    j += 1
            if puente_encontrado:
                break
            i += 1

        if not puente_encontrado:
            break   # no hay más puentes, terminar

        # ── Aplicar el reemplazo en el código fuente ──────────────────
        pte = puente_encontrado
        nombre   = pte['nombre']
        destino  = pte['destino']

        # 1. Reemplazar todas las llamadas  nombre(  por  destino(
        #    usando regex de palabra completa para no tocar subcadenas
        codigo_nuevo = re.sub(
            r'(?<![A-Za-z0-9_-])' + re.escape(nombre) + r'(?=\s*\()',
            destino,
            codigo
        )

        # 2. Eliminar la definición completa de la función puente
        #    Reconstruir el código sin los tokens de esa definición
        toks2 = tokenizar(codigo_nuevo)
        n2 = len(toks2)


        lineas = codigo_nuevo.split('\n')
        # Identificar el rango de líneas del bloque de la función
        # Buscar en el código original la línea donde empieza
        inicio_lin = None
        fin_lin    = None
        depth2     = 0
        dentro     = False
        for li, linea in enumerate(lineas):
            pass

        # Enfoque más robusto: usar el código ORIGINAL para encontrar las líneas
        lineas_orig = codigo.split('\n')
        inicio_lin = None
        fin_lin    = None
        depth2     = 0
        dentro     = False

        # El nombre de la función es 'nombre' — buscamos su definición
        patron_def = re.compile(
            r'\b' + re.escape(nombre[1:] if nombre.startswith('-') else nombre)
        )
        for li, linea in enumerate(lineas_orig):
            if not dentro:
                toks_lin = tokenizar(linea)
                tipos_en_lin  = [t[0] for t in toks_lin if t[0] in TIPOS_DATO]
                nombres_en_lin = [t[0] for t in toks_lin if RE_IDENTIFICADOR.match(t[0])]
                tiene_tipo   = bool(tipos_en_lin)
                tiene_nombre = nombre in nombres_en_lin
                # Verificar que sea una definición (siguiente token tras nombre es '(')
                es_def = False
                for ti, (tv, _) in enumerate(toks_lin):
                    if tv == nombre and ti+1 < len(toks_lin) and toks_lin[ti+1][0] == '(':
                        es_def = True
                        break
                if tiene_tipo and tiene_nombre and es_def:
                    inicio_lin = li
                    depth2 = linea.count('{') - linea.count('}')
                    dentro = True
            else:
                depth2 += linea.count('{') - linea.count('}')
                if depth2 <= 0:
                    fin_lin = li
                    break

        if inicio_lin is not None and fin_lin is not None:
            lineas_opt = (lineas_orig[:inicio_lin]
                          + lineas_orig[fin_lin+1:])
            codigo = '\n'.join(lineas_opt).strip()
            # Ahora aplicar el reemplazo de nombre → destino al código sin la definición
            codigo = re.sub(
                r'(?<![A-Za-z0-9_-])' + re.escape(nombre) + r'(?=\s*\()',
                destino,
                codigo
            )
        else:
            codigo = codigo_nuevo

        reemplazos.append({
            'eliminada': nombre,
            'reemplazada_por': destino,
        })

    return codigo, reemplazos



# Mapa de operadores relacionales a mnemonicos de salto condicional
_REL_A_JCC = {
    '==': 'EQ',
    '!=': 'NE',
    '>':  'GT',
    '>=': 'GE',
    '<':  'LT',
    '<=': 'LE',
}

def generar_codigo_objeto(triplo):
    lineas = []
    RE_TEMP = re.compile(r'^T\d+$')

    # ── Calcular qué renglones son destino de salto ──────────────────
    destinos_salto = set()
    for nro, obj, fuente, op in triplo:
        if op == 'JMP':
            try: destinos_salto.add(int(obj))
            except (ValueError, TypeError): pass
        if fuente in ('true', 'false'):
            try: destinos_salto.add(int(obj))
            except (ValueError, TypeError): pass

    def et(n):
        return f'ET{n}'

    # ── Estado del generador
    # reg_de_temp[Tx] = ('AX'|'BX'|'AL'|'BL'|'AH', bits)
    #   Indica en qué registro vive actualmente el temporal Tx.
    # val_de_temp[Tx] = valor_real (la variable/constante asignada con =)
    #   Se usa solo para la primera asignación T1 = valor antes de una op.
    reg_de_temp = {}   # Tx → (reg, bits)
    val_de_temp = {}   # Tx → valor_real (solo para la asignación previa a op)

    ultimo_reg  = None   # registro donde quedó el último resultado aritmético
    ultimo_bits = None   # 8 ó 16

    n = len(triplo)
    i = 0

    while i < n:
        nro, obj, fuente, op = triplo[i]

        # ── Etiqueta si este renglón es destino de algún salto ────────
        try:
            if int(nro) in destinos_salto:
                lineas.append(f'{et(int(nro))}:')
        except (ValueError, TypeError):
            pass

        # ── JMP incondicional
        if op == 'JMP':
            try:
                lineas.append(f'    JMP {et(int(obj))}')
            except (ValueError, TypeError):
                lineas.append(f'    JMP {obj}')
            ultimo_reg  = None
            ultimo_bits = None
            reg_de_temp.clear()
            val_de_temp.clear()
            i += 1
            continue

        # ── Filas true/false (ya consumidas por el bloque relacional) ─
        if fuente in ('true', 'false'):
            i += 1
            continue

        # ── Comparación relacional ────────────────────────────────────
        # Patrón:  T1  var  =   →   T1  val  rel_op   →  true/false
        if op in _REL_A_JCC:
            # El lado izquierdo es obj (un temporal); su valor real está en val_de_temp
            val_izq = val_de_temp.get(obj, obj)
            val_der = fuente if not RE_TEMP.match(fuente) else val_de_temp.get(fuente, fuente)
            jcc = _REL_A_JCC[op]

            lineas.append(f'    MOV AX, {val_izq}')
            lineas.append(f'    CMP AX, {val_der}')

            # Consumir las filas true/false que siguen
            dest_true = dest_false = None
            j = i + 1
            while j < n:
                _, jobj, jfuente, _ = triplo[j]
                if jfuente == 'true':
                    try: dest_true = int(jobj)
                    except: dest_true = jobj
                    j += 1
                elif jfuente == 'false':
                    try: dest_false = int(jobj)
                    except: dest_false = jobj
                    j += 1
                else:
                    break

            if dest_true  is not None: lineas.append(f'    {jcc} {et(dest_true)}')
            if dest_false is not None: lineas.append(f'    JMP {et(dest_false)}')

            # Limpiar el temporal de la comparación
            val_de_temp.pop(obj, None)
            reg_de_temp.pop(obj, None)
            ultimo_reg  = None
            ultimo_bits = None
            i = j
            continue

        # ── Asignación T1 = valor_real (primer paso de expresión) ─────
        # Cuando obj es temporal y fuente NO es temporal: es la carga inicial.
        # Solo la guardamos; no emitimos código todavía, ya que la instrucción
        # real (*, /, +, -) la usará en el paso siguiente.
        if op == '=' and RE_TEMP.match(str(obj)):
            # Puede ser T1 = var/constante (carga previa a una operación)
            # O puede ser T1 = otro_temporal (propagación de resultado)
            if RE_TEMP.match(str(fuente)):
                # T1 = T2: propagar el registro
                if fuente in reg_de_temp:
                    reg_de_temp[obj] = reg_de_temp[fuente]
                if fuente in val_de_temp:
                    val_de_temp[obj] = val_de_temp[fuente]
            else:
                val_de_temp[obj] = fuente
            i += 1
            continue

        # ── Asignación var_real = T1  (escritura final del resultado) ─
        if op == '=' and not RE_TEMP.match(str(obj)):
            if RE_TEMP.match(str(fuente)):
                # fuente es un temporal; puede vivir en un registro
                if fuente in reg_de_temp:
                    reg, _ = reg_de_temp[fuente]
                    lineas.append(f'    MOV {obj}, {reg}')
                elif fuente in val_de_temp:
                    # El temporal solo tiene valor, no fue procesado aún
                    # (asignación simple: var = otra_var o constante)
                    v = val_de_temp[fuente]
                    lineas.append(f'    MOV AX, {v}')
                    lineas.append(f'    MOV {obj}, AX')
                else:
                    lineas.append(f'    MOV AX, {fuente}')
                    lineas.append(f'    MOV {obj}, AX')
                reg_de_temp.pop(fuente, None)
                val_de_temp.pop(fuente, None)
            else:
                # var = constante/var directa (sin temporal)
                lineas.append(f'    MOV AX, {fuente}')
                lineas.append(f'    MOV {obj}, AX')
            ultimo_reg  = None
            ultimo_bits = None
            i += 1
            continue

        # ── Multiplicación (*)
        # obj = T1 (acumulador),  fuente = multiplicador
        if op == '*':
            val1 = val_de_temp.get(obj, obj)   # multiplicando
            val2 = fuente if not RE_TEMP.match(str(fuente)) else val_de_temp.get(fuente, fuente)

            lineas.append(f'    MOV AL, {val1}')
            lineas.append(f'    MOV BL, {val2}')
            lineas.append(f'    MUL BL')
            # Resultado en AX (16 bits)
            reg_de_temp[obj] = ('AX', 16)
            val_de_temp.pop(obj, None)
            ultimo_reg  = 'AX'
            ultimo_bits = 16
            i += 1
            continue

        # ── División (/) ──────────────────────────────────────────────
        if op == '/':
            val1 = val_de_temp.get(obj, obj)   # dividendo
            val2 = fuente if not RE_TEMP.match(str(fuente)) else val_de_temp.get(fuente, fuente)

            # Si el dividendo ya está en AX (resultado de MUL anterior), omitir MOV AX
            if reg_de_temp.get(obj, (None,))[0] != 'AX':
                lineas.append(f'    MOV AX, {val1}')

            lineas.append(f'    MOV BL, {val2}')
            lineas.append(f'    DIV BL')
            # Cociente en AL (8 bits)
            reg_de_temp[obj] = ('AL', 8)
            val_de_temp.pop(obj, None)
            ultimo_reg  = 'AL'
            ultimo_bits = 8
            i += 1
            continue

        # ── Módulo (%) ────────────────────────────────────────────────
        if op == '%':
            val1 = val_de_temp.get(obj, obj)   # dividendo
            val2 = fuente if not RE_TEMP.match(str(fuente)) else val_de_temp.get(fuente, fuente)

            if reg_de_temp.get(obj, (None,))[0] != 'AX':
                lineas.append(f'    MOV AX, {val1}')

            lineas.append(f'    MOV BL, {val2}')
            lineas.append(f'    DIV BL')
            # Residuo en AH (8 bits)
            reg_de_temp[obj] = ('AH', 8)
            val_de_temp.pop(obj, None)
            ultimo_reg  = 'AH'
            ultimo_bits = 8
            i += 1
            continue

        # ── Suma (+) / Resta (-) ──────────────────────────────────────
        if op in ('+', '-'):
            mnem = 'ADD' if op == '+' else 'SUB'

            # Obtener el operando derecho (fuente)
            val2 = fuente if not RE_TEMP.match(str(fuente)) else val_de_temp.get(fuente, fuente)
            reg_fuente = None
            if RE_TEMP.match(str(fuente)) and fuente in reg_de_temp:
                reg_fuente, bits_fuente = reg_de_temp[fuente]

            # Obtener el acumulador (obj) y en qué registro vive
            reg_obj, bits_obj = reg_de_temp.get(obj, (None, None))

            if reg_obj is not None:
                # El acumulador ya está en un registro
                if bits_obj == 8:
                    # Resultado previo en 8 bits (AL o AH) → extender a 16 con BX.
                    # Si el resultado es el RESIDUO (AH), limpiar AL para que AX = residuo.
                    # Si el resultado es el COCIENTE (AL), limpiar AH para que AX = cociente.
                    if reg_obj == 'AH':
                        lineas.append(f'    MOV AL, 0')   # residuo en AH, limpiar AL
                    else:
                        lineas.append(f'    MOV AH, 0')   # cociente en AL, limpiar AH
                    if reg_fuente:
                        lineas.append(f'    MOV BX, {reg_fuente}')
                    else:
                        lineas.append(f'    MOV BX, {val2}')
                    lineas.append(f'    {mnem} BX, AX')
                    reg_de_temp[obj] = ('BX', 16)
                    ultimo_reg  = 'BX'
                    ultimo_bits = 16
                else:
                    # 16 bits: operar directamente
                    operando = reg_fuente if reg_fuente else val2
                    lineas.append(f'    {mnem} {reg_obj}, {operando}')
                    reg_de_temp[obj] = (reg_obj, bits_obj)
                    ultimo_reg  = reg_obj
                    ultimo_bits = bits_obj
            else:
                # El acumulador no está en registro aún.
                val1 = val_de_temp.get(obj, obj)

                if reg_fuente and bits_fuente == 8:
                    # La fuente (temporal derecho) está en AL o AH (8 bits).
                    # Extender: si es AH (residuo), limpiar AL; si es AL (cociente), limpiar AH.
                    if reg_fuente == 'AH':
                        lineas.append(f'    MOV AL, 0')
                    else:
                        lineas.append(f'    MOV AH, 0')
                    lineas.append(f'    MOV BX, {val1}')
                    lineas.append(f'    {mnem} BX, AX')
                    reg_de_temp[obj] = ('BX', 16)
                    ultimo_reg  = 'BX'
                    ultimo_bits = 16

                elif reg_fuente and reg_fuente == 'AX':
                    # La fuente ya ocupa AX (resultado de MUL, 16 bits).
                    # No podemos hacer MOV AX, val1 porque sobreescribiría AX.
                    # Usamos BX para el acumulador: MOV BX, val1 / ADD BX, AX
                    lineas.append(f'    MOV BX, {val1}')
                    lineas.append(f'    {mnem} BX, AX')
                    reg_de_temp[obj] = ('BX', 16)
                    ultimo_reg  = 'BX'
                    ultimo_bits = 16

                else:
                    # Caso general: cargar en AX y operar
                    lineas.append(f'    MOV AX, {val1}')
                    operando = reg_fuente if reg_fuente else val2
                    lineas.append(f'    {mnem} AX, {operando}')
                    reg_de_temp[obj] = ('AX', 16)
                    ultimo_reg  = 'AX'
                    ultimo_bits = 16

            val_de_temp.pop(obj, None)
            val_de_temp.pop(fuente, None)
            if reg_fuente:
                reg_de_temp.pop(fuente, None)
            i += 1
            continue

        # ── Operador no reconocido: saltar ────────────────────────────
        i += 1

    return lineas


def formatear_codigo_objeto(lineas):
    cabecera = [
    ]
    return '\n'.join(cabecera + lineas)


# ══════════════════════════════════════════════════════════════════════
#  INTERFAZ GRÁFICA
# ══════════════════════════════════════════════════════════════════════
class App:
    BG    = '#0d1117'
    PANEL = '#161b22'
    BRD   = '#21262d'
    INP   = '#0d1117'
    GRN   = '#39d353'
    BLU   = '#58a6ff'
    RED   = '#f78166'
    YEL   = '#e3b341'
    MUT   = '#6e7681'
    TXT   = '#c9d1d9'
    RA    = '#161b22'
    RB    = '#1c2128'

    def __init__(self, root):
        self.root = root
        self.root.title('Simulador de Compilador  ·  Lenguajes y Autómatas II  ·  7SB')
        self.root.configure(bg=self.BG)
        self.root.geometry('1550x900')
        self.root.minsize(1200, 700)
        FM = ('Courier New', 11)
        self.fm  = FM
        self.ft  = ('Courier New', 14, 'bold')
        self.fl  = ('Courier New', 10, 'bold')
        self.fs  = ('Courier New', 9)
        self.fb  = ('Courier New', 10, 'bold')
        self._ui()

    def _btn(self, p, txt, cmd, bg, fg):
        return tk.Button(p, text=txt, command=cmd, font=self.fb,
                         bg=bg, fg=fg, activebackground=self.BLU,
                         activeforeground='#0d1117', relief='flat', bd=0,
                         padx=12, pady=4, cursor='hand2')

    def _ui(self):
        # Header
        h = tk.Frame(self.root, bg=self.PANEL, height=54)
        h.pack(fill='x'); h.pack_propagate(False)
        tk.Label(h, text='◈ SIMULADOR DE COMPILADOR',
                 font=self.ft, bg=self.PANEL, fg=self.GRN).pack(side='left', padx=18, pady=10)
        tk.Label(h, text='Lenguajes y Autómatas II · 7SB',
                 font=self.fs, bg=self.PANEL, fg=self.MUT).pack(side='left', pady=10)
        bf = tk.Frame(h, bg=self.PANEL); bf.pack(side='right', padx=12)
        self._btn(bf,'▶  ANALIZAR',    self.run,    self.GRN,'#0d1117').pack(side='left',padx=5,pady=8)
        self._btn(bf,'⬇  EXPORTAR CSV',self.export, self.BLU,'#0d1117').pack(side='left',padx=5,pady=8)
        self._btn(bf,'✕  LIMPIAR',     self.clear,  self.BRD,self.TXT).pack(side='left',padx=5,pady=8)
        tk.Frame(self.root, bg=self.GRN, height=2).pack(fill='x')

        # Body
        main = tk.Frame(self.root, bg=self.BG)
        main.pack(fill='both', expand=True, padx=10, pady=8)

        # Editor
        left = tk.Frame(main, bg=self.BG)
        left.pack(side='left', fill='both', expand=True, padx=(0,6))
        tk.Label(left, text='📝  CÓDIGO FUENTE', font=self.fl,
                 bg=self.BG, fg=self.GRN).pack(anchor='w', pady=(0,4))
        wrap = tk.Frame(left, bg=self.BRD, bd=1)
        wrap.pack(fill='both', expand=True)
        self.lnos = tk.Text(wrap, width=4, state='disabled',
                            bg='#0a0e14', fg=self.MUT, font=self.fm,
                            relief='flat', bd=0, padx=6, pady=6)
        self.lnos.pack(side='left', fill='y')
        tk.Frame(wrap, bg=self.BRD, width=1).pack(side='left', fill='y')
        self.ed = scrolledtext.ScrolledText(
            wrap, font=self.fm, bg=self.INP, fg=self.TXT,
            insertbackground=self.GRN, selectbackground='#1f4080',
            relief='flat', bd=0, padx=12, pady=6, wrap='none', undo=True)
        self.ed.pack(side='left', fill='both', expand=True)
        self.ed.bind('<KeyRelease>',    self._lnos)
        self.ed.bind('<ButtonRelease>', self._lnos)

        # Notebook
        right = tk.Frame(main, bg=self.BG, width=760)
        right.pack(side='right', fill='both', expand=True)
        right.pack_propagate(False)
        st = ttk.Style(); st.theme_use('default')
        st.configure('N.TNotebook', background=self.BG, borderwidth=0, tabmargins=0)
        st.configure('N.TNotebook.Tab', background=self.PANEL, foreground=self.MUT,
                     font=self.fl, padding=[12,7], borderwidth=0)
        st.map('N.TNotebook.Tab',
               background=[('selected',self.BLU)],
               foreground=[('selected','#0d1117')])
        self.nb = ttk.Notebook(right, style='N.TNotebook')
        self.nb.pack(fill='both', expand=True)

        t1=tk.Frame(self.nb,bg=self.BG); self.nb.add(t1,text='  Tabla de Simbolos  ')
        t2=tk.Frame(self.nb,bg=self.BG); self.nb.add(t2,text='  Funciones  ')
        t3=tk.Frame(self.nb,bg=self.BG); self.nb.add(t3,text='  Tabla de Errores  ')
        t4=tk.Frame(self.nb,bg=self.BG); self.nb.add(t4,text='  Tokens  ')
        t5=tk.Frame(self.nb,bg=self.BG); self.nb.add(t5,text='  Triplo  ')
        t6=tk.Frame(self.nb,bg=self.BG); self.nb.add(t6,text='  Opt: No Usados  ')
        t7=tk.Frame(self.nb,bg=self.BG); self.nb.add(t7,text='  Opt: Mirilla  ')
        t8=tk.Frame(self.nb,bg=self.BG); self.nb.add(t8,text='  Codigo Objeto  ')
        t9=tk.Frame(self.nb,bg=self.BG); self.nb.add(t9,text='  Codigo Optimizado  ')

        # Ocultar pestanas que no se necesitan (Funciones, Tokens, Opt1, Opt2)
        self.nb.hide(t2)
        self.nb.hide(t4)
        self.nb.hide(t6)
        self.nb.hide(t7)

        self.tsim  = self._tv(t1,['Lexema','Tipo de Dato'],      [220,220])
        self.tfunc = self._tv(t2,['Lexema','Tipo Retorno'],      [220,220])
        self.terr  = self._tv(t3,['Token','Lexema','Renglon','Descripcion'],[55,110,60,370])
        self.ttok  = self._tv(t4,['Lexema','Categoria','Linea'],[200,200,55])
        self.ttrip = self._tv(t5,['Nro','Dato Objeto','Dato Fuente','Operador'],[55,200,200,120])
        self.topt1 = self._tv(t6,['Nro Original','Dato Objeto','Dato Fuente','Operador'],[100,180,180,120])
        self.topt2 = self._tv(t7,['Funcion Eliminada','Reemplazada Por','Descripcion'],[180,180,300])

        # ── Pestana Codigo Objeto ────────────────────────────────────
        cod_frame = tk.Frame(t8, bg=self.BG)
        cod_frame.pack(fill='both', expand=True, padx=4, pady=4)
        btn_bar = tk.Frame(cod_frame, bg=self.BG)
        btn_bar.pack(fill='x', pady=(0,4))
        self._btn(btn_bar, 'Exportar .TXT', self.export_codigo_objeto,
                  self.YEL, '#0d1117').pack(side='left', padx=4, pady=2)
        self.tcod = scrolledtext.ScrolledText(
            cod_frame, font=('Courier New', 11),
            bg='#0a0e14', fg='#c9d1d9',
            insertbackground=self.GRN,
            relief='flat', bd=0, padx=12, pady=8,
            wrap='none', state='disabled')
        self.tcod.pack(fill='both', expand=True)
        self.tcod.tag_configure('etiqueta',    foreground=self.YEL,  font=('Courier New',11,'bold'))
        self.tcod.tag_configure('comentario',  foreground=self.MUT)
        self.tcod.tag_configure('jmp',         foreground='#ff7b72')
        self.tcod.tag_configure('mov',         foreground='#79c0ff')
        self.tcod.tag_configure('arith',       foreground='#7ee787')

        # ── Pestana Codigo Optimizado ────────────────────────────────
        opt_frame = tk.Frame(t9, bg=self.BG)
        opt_frame.pack(fill='both', expand=True, padx=4, pady=4)
        self.topt_src = scrolledtext.ScrolledText(
            opt_frame, font=('Courier New', 11),
            bg='#0a0e14', fg='#c9d1d9',
            insertbackground=self.GRN,
            relief='flat', bd=0, padx=12, pady=8,
            wrap='none', state='disabled')
        self.topt_src.pack(fill='both', expand=True)
        self.topt_src.tag_configure('kw',      foreground='#ff7b72', font=('Courier New',11,'bold'))
        self.topt_src.tag_configure('tipo',    foreground='#d2a8ff', font=('Courier New',11,'bold'))
        self.topt_src.tag_configure('num',     foreground='#79c0ff')
        self.topt_src.tag_configure('ident',   foreground='#7ee787')
        self.topt_src.tag_configure('op',      foreground=self.YEL)
        self.topt_src.tag_configure('str_lit', foreground='#a5d6ff')
        self.topt_src.tag_configure('normal',  foreground='#c9d1d9')

        # Status
        self.sv = tk.StringVar(value='Listo — escribe código y presiona ▶ ANALIZAR')
        tk.Label(self.root, textvariable=self.sv, font=self.fs,
                 bg=self.PANEL, fg=self.MUT, anchor='w', padx=14).pack(fill='x',side='bottom')

        self._ej(); self._lnos()

    def _tv(self, parent, cols, widths):
        st = ttk.Style()
        uid = re.sub(r'\W','',cols[0])
        sn = f'TV{uid}.Treeview'
        st.configure(sn, background=self.RA, foreground=self.TXT,
                     fieldbackground=self.RA, rowheight=25, font=self.fs, borderwidth=0)
        st.configure(f'{sn}.Heading', background=self.PANEL,
                     foreground=self.BLU, font=self.fl, relief='flat')
        st.map(sn, background=[('selected','#1f4080')], foreground=[('selected','#fff')])
        fr = tk.Frame(parent, bg=self.BG)
        fr.pack(fill='both', expand=True, padx=4, pady=4)
        tv = ttk.Treeview(fr, columns=cols, show='headings', style=sn)
        for i,col in enumerate(cols):
            tv.heading(col, text=col)
            tv.column(col, width=widths[i], anchor='w', stretch=(i==len(cols)-1))
        sb = ttk.Scrollbar(fr, orient='vertical', command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side='right', fill='y'); tv.pack(fill='both', expand=True)
        tv.tag_configure('odd',  background=self.RB)
        tv.tag_configure('even', background=self.RA)
        tv.tag_configure('err',  background='#2d1515', foreground=self.RED)
        tv.tag_configure('tri',  background='#0d1f0d', foreground='#7ee787')   # triplo resaltado
        tv.tag_configure('jump', background='#1a1a2e', foreground=self.YEL)    # filas JMP/true/false
        return tv

    def _lnos(self, _=None):
        n = self.ed.get('1.0','end-1c').count('\n') + 1
        self.lnos.configure(state='normal')
        self.lnos.delete('1.0','end')
        self.lnos.insert('1.0', '\n'.join(str(i) for i in range(1, n+1)))
        self.lnos.configure(state='disabled')

    def _ej(self):
        # El ejemplo demuestra ambas optimizaciones:
        # 1. Mirilla: -Calculo() es puente de -Suma() (solo llama a -Suma y retorna)
        # 2. Resultado no usado: -Bb2 = -Aa1 + -Dos2 genera un temporal
        #    cuyo resultado nunca se usa en instrucciones posteriores del triplo
        self.ed.insert('1.0',
            'ENTERAS -Aa1 , -Bb2 , -Cc3 , -Dd4;\n'
            '\n'
            'ENTERAS -Suma(ENTERAS -Xx1 , ENTERAS -Yy1)\n'
            '{\n'
            '   -Cc3 = -Xx1 + -Yy1 ;\n'
            '   return -Cc3;\n'
            '}\n'
            '\n'
            'ENTERAS -Calculo(ENTERAS -Pp1 , ENTERAS -Qq2)\n'
            '{\n'
            '   -Dd4 = -Suma( -Pp1 , -Qq2 ) ;\n'
            '   return -Dd4;\n'
            '}\n'
            '\n'
            '-Aa1 = 10 ;\n'
            '-Bb2 = -Aa1 + 5 ;\n'
            '-Cc3 = -Calculo( -Aa1 , -Bb2 ) ;\n'
        )

    def _clr_tv(self):
        for tv in (self.tsim,self.tfunc,self.terr,self.ttok,self.ttrip,self.topt1,self.topt2):
            for item in tv.get_children(): tv.delete(item)
        for tw in (self.tcod, self.topt_src):
            tw.configure(state='normal')
            tw.delete('1.0', 'end')
            tw.configure(state='disabled')

    def run(self):
        cod_original = self.ed.get('1.0','end-1c').strip()
        if not cod_original:
            messagebox.showwarning('Sin código','Escribe código para analizar.'); return

        # ── Optimización 2: Mirilla (se aplica primero, al código fuente) ─
        cod_opt, reemplazos_mirilla = optimizar_mirilla(cod_original)
        self._reemplazos_mirilla = reemplazos_mirilla

        # El código que se analiza es el ya optimizado por mirilla
        cod = cod_opt
        self._cod_optimizado = cod_opt   # guardar para exportar

        # ── Análisis semántico (sobre código optimizado) ───────────────
        ts, tf, te = analizar(cod)
        self._ts, self._tf, self._te = ts, tf, te

        # ── Generación de triplo (sobre código optimizado) ────────────
        try:
            triplo_raw = generar_triplo(cod)
        except Exception as e:
            triplo_raw = []
            messagebox.showwarning('Triplo','No se pudo generar el triplo:\n' + str(e))

        # ── Optimización 1: Resultado no usado (sobre el triplo) ──────
        triplo_opt, filas_eliminadas_nros = optimizar_resultado_no_usado(triplo_raw)
        self._triplo          = triplo_opt
        self._triplo_raw      = triplo_raw
        self._filas_eliminadas = filas_eliminadas_nros

        # Las filas eliminadas (para mostrar en la pestaña de opt)
        eliminadas_detalle = [f for f in triplo_raw if f[0] in filas_eliminadas_nros]

        self._clr_tv()

        # Tabla de símbolos
        for idx,(k,v) in enumerate(ts.items()):
            self.tsim.insert('','end',values=(k,v),tags=('odd' if idx%2 else 'even',))

        # Tabla de funciones
        for idx,(k,v) in enumerate(tf.items()):
            self.tfunc.insert('','end',values=(k,v),tags=('odd' if idx%2 else 'even',))

        # Tabla de errores
        for row in te:
            self.terr.insert('','end',values=row,tags=('err',))

        # Tokens (del código optimizado)
        traw = tokenizar(cod)
        for idx,(lex,ln) in enumerate(traw):
            self.ttok.insert('','end',values=(lex,clasificar_token(lex),ln),
                             tags=('odd' if idx%2 else 'even',))

        # Triplo optimizado (resultado final)
        for idx, fila in enumerate(triplo_opt):
            nro, obj, fuente, op = fila
            if op in ('JMP',) or fuente in ('true','false'):
                tag = 'jump'
            else:
                tag = 'odd' if idx % 2 else 'even'
            self.ttrip.insert('','end', values=(nro, obj, fuente, op), tags=(tag,))

        # ── Pestaña Opt 1: Instrucciones eliminadas (resultado no usado) ─
        if eliminadas_detalle:
            for idx, fila in enumerate(eliminadas_detalle):
                nro, obj, fuente, op = fila
                self.topt1.insert('','end', values=(nro, obj, fuente, op), tags=('err',))
        else:
            self.topt1.insert('','end',
                values=('—','—','—','Sin instrucciones eliminadas'),
                tags=('even',))

        # ── Pestaña Opt 2: Reemplazos de mirilla ──────────────────────
        if reemplazos_mirilla:
            for idx, rep in enumerate(reemplazos_mirilla):
                desc = (f'Función puente eliminada: sus llamadas '
                        f'se redirigen a {rep["reemplazada_por"]}')
                self.topt2.insert('','end',
                    values=(rep['eliminada'], rep['reemplazada_por'], desc),
                    tags=('tri' if idx%2 else 'even',))
        else:
            self.topt2.insert('','end',
                values=('—','—','Sin funciones puente detectadas'),
                tags=('even',))

        ne  = len(te)
        n_elim   = len(filas_eliminadas_nros)
        n_mirilla = len(reemplazos_mirilla)

        # ── Generación de código objeto ───────────────────────────────
        try:
            self._codigo_objeto_lineas = generar_codigo_objeto(triplo_opt)
        except Exception as e:
            self._codigo_objeto_lineas = [f'; Error al generar codigo objeto: {e}']

        # Mostrar código objeto en el widget de texto
        texto_cod = formatear_codigo_objeto(self._codigo_objeto_lineas)
        self.tcod.configure(state='normal')
        self.tcod.delete('1.0', 'end')
        # Insertar línea a línea con resaltado
        for linea in texto_cod.split('\n'):
            stripped = linea.strip()
            if stripped.startswith(';'):
                self.tcod.insert('end', linea + '\n', 'comentario')
            elif stripped.endswith(':'):
                self.tcod.insert('end', linea + '\n', 'etiqueta')
            elif stripped.upper().startswith('JMP') or stripped.upper().startswith('EQ') \
                 or stripped.upper().startswith('NE') or stripped.upper().startswith('GT') \
                 or stripped.upper().startswith('GE') or stripped.upper().startswith('LT') \
                 or stripped.upper().startswith('LE') or stripped.upper().startswith('CMP'):
                self.tcod.insert('end', linea + '\n', 'jmp')
            elif stripped.upper().startswith('MOV'):
                self.tcod.insert('end', linea + '\n', 'mov')
            elif any(stripped.upper().startswith(m)
                     for m in ('ADD','SUB','MUL','DIV')):
                self.tcod.insert('end', linea + '\n', 'arith')
            else:
                self.tcod.insert('end', linea + '\n')
        self.tcod.configure(state='disabled')

        # ── Pestaña Código Optimizado ─────────────────────────────────
        self.topt_src.configure(state='normal')
        self.topt_src.delete('1.0', 'end')
        _KW   = {'for', 'while', 'return', 'if', 'else'}
        _TIPO = TIPOS_DATO
        for linea in cod.split('\n'):
            toks_lin = tokenizar(linea)
            pos = 0
            for lex, _ in toks_lin:
                # encontrar posición real del lexema en la línea
                idx = linea.find(lex, pos)
                if idx > pos:
                    self.topt_src.insert('end', linea[pos:idx], 'normal')
                if lex in _KW:
                    self.topt_src.insert('end', lex, 'kw')
                elif lex in _TIPO:
                    self.topt_src.insert('end', lex, 'tipo')
                elif RE_IDENTIFICADOR.match(lex):
                    self.topt_src.insert('end', lex, 'ident')
                elif RE_REAL.match(lex) or RE_ENTERO.match(lex):
                    self.topt_src.insert('end', lex, 'num')
                elif RE_CADENA.match(lex):
                    self.topt_src.insert('end', lex, 'str_lit')
                elif lex in ('+','-','*','/','%','=','==','!=','<','>','<=','>=','&&','||'):
                    self.topt_src.insert('end', lex, 'op')
                else:
                    self.topt_src.insert('end', lex, 'normal')
                pos = idx + len(lex)
            # resto de la línea si quedó algo
            if pos < len(linea):
                self.topt_src.insert('end', linea[pos:], 'normal')
            self.topt_src.insert('end', '\n')
        self.topt_src.configure(state='disabled')
        self.sv.set(
            f'Completo · {len(traw)} tokens · {len(ts)} simbolos · '
            f'{ne} error{"es" if ne!=1 else ""} · '
            f'{len(triplo_opt)} instr. triplo · '
            f'Opt: {n_elim} fila{"s" if n_elim!=1 else ""} eliminada{"s" if n_elim!=1 else ""} · '
            f'{n_mirilla} reemplazo{"s" if n_mirilla!=1 else ""} mirilla · '
            f'{len(self._codigo_objeto_lineas)} instr. ensamblador'
        )
        if ne:
            self.nb.select(1)   # Tab de errores (indice visible 1)
        elif triplo_opt:
            self.nb.select(2)   # Tab de Triplo (indice visible 2)

    def export(self):
        if not hasattr(self,'_ts'):
            messagebox.showinfo('Analiza primero','Ejecuta el análisis antes de exportar.'); return
        ruta = filedialog.asksaveasfilename(
            defaultextension='.csv',
            filetypes=[('CSV','*.csv'),('Todos','*.*')],
            title='Guardar resultados CSV',
            initialfile='compilador_salida')
        if not ruta: return
        base = ruta.replace('.csv','')

        with open(f'{base}_simbolos.csv','w',newline='',encoding='utf-8') as f:
            w=csv.writer(f); w.writerow(['Lexema','Tipo de Dato']); w.writerows(self._ts.items())

        with open(f'{base}_funciones.csv','w',newline='',encoding='utf-8') as f:
            w=csv.writer(f); w.writerow(['Lexema','Tipo Retorno']); w.writerows(self._tf.items())

        with open(f'{base}_errores.csv','w',newline='',encoding='utf-8') as f:
            w=csv.writer(f); w.writerow(['Token','Lexema','Renglón','Descripción']); w.writerows(self._te)

        # ── Exportar triplo optimizado ────────────────────────────────
        with open(f'{base}_triplo.csv','w',newline='',encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['Nro','Dato Objeto','Dato Fuente','Operador'])
            w.writerows(self._triplo)

        # ── Exportar optimización 1: resultado no usado ───────────────
        with open(f'{base}_opt_no_usado.csv','w',newline='',encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['Nro Original','Dato Objeto','Dato Fuente','Operador'])
            eliminadas = [r for r in self._triplo_raw if r[0] in self._filas_eliminadas]
            w.writerows(eliminadas)

        # ── Exportar optimización 2: mirilla ─────────────────────────
        with open(f'{base}_opt_mirilla.csv','w',newline='',encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['Función Eliminada','Reemplazada Por','Descripción'])
            for rep in self._reemplazos_mirilla:
                w.writerow([rep['eliminada'], rep['reemplazada_por'],
                             f'Función puente eliminada; llamadas redirigidas a {rep["reemplazada_por"]}'])

        # ── Exportar código optimizado como .txt ─────────────────────
        with open(f'{base}_codigo_optimizado.txt','w',encoding='utf-8') as f:
            f.write('=' * 60 + '\n')
            f.write('  CÓDIGO OPTIMIZADO — Simulador de Compilador\n')
            f.write('  Lenguajes y Autómatas II · Grupo 7SB\n')
            f.write('=' * 60 + '\n\n')
            if self._reemplazos_mirilla:
                f.write('── Optimizaciones de mirilla aplicadas:\n')
                for rep in self._reemplazos_mirilla:
                    f.write(f'   • Función puente eliminada: {rep["eliminada"]}\n')
                    f.write(f'     Reemplazada por: {rep["reemplazada_por"]}\n')
                f.write('\n')
            if self._filas_eliminadas:
                f.write(f'── Instrucciones eliminadas del triplo (resultado no usado):\n')
                f.write(f'   Filas originales: {self._filas_eliminadas}\n\n')
            f.write('── Código fuente optimizado:\n\n')
            f.write(self._cod_optimizado)
            f.write('\n')

        # ── Exportar código objeto como .txt ─────────────────────────
        cod_obj_lineas = getattr(self, '_codigo_objeto_lineas', [])
        with open(f'{base}_codigo_objeto.txt', 'w', encoding='utf-8') as f:
            f.write(formatear_codigo_objeto(cod_obj_lineas))

        messagebox.showinfo('Exportado ✔',
            f'Archivos guardados:\n'
            f'  • {os.path.basename(base)}_simbolos.csv\n'
            f'  • {os.path.basename(base)}_funciones.csv\n'
            f'  • {os.path.basename(base)}_errores.csv\n'
            f'  • {os.path.basename(base)}_triplo.csv\n'
            f'  • {os.path.basename(base)}_opt_no_usado.csv\n'
            f'  • {os.path.basename(base)}_opt_mirilla.csv\n'
            f'  • {os.path.basename(base)}_codigo_optimizado.txt\n'
            f'  • {os.path.basename(base)}_codigo_objeto.txt\n\n'
            f'Carpeta: {os.path.dirname(ruta)}')
        self.sv.set(f'Archivos exportados en: {os.path.dirname(ruta)}')

    def export_codigo_objeto(self):
        if not hasattr(self, '_codigo_objeto_lineas') or not self._codigo_objeto_lineas:
            messagebox.showinfo('Analiza primero', 'Ejecuta el analisis antes de exportar.'); return
        ruta = filedialog.asksaveasfilename(
            defaultextension='.txt',
            filetypes=[('Texto', '*.txt'), ('Todos', '*.*')],
            title='Guardar codigo objeto',
            initialfile='codigo_objeto')
        if not ruta: return
        texto = formatear_codigo_objeto(self._codigo_objeto_lineas)
        with open(ruta, 'w', encoding='utf-8') as f:
            f.write(texto)
        messagebox.showinfo('Exportado', f'Codigo objeto guardado en:\n{ruta}')
        self.sv.set(f'Codigo objeto exportado: {ruta}')

    def clear(self):
        self.ed.delete('1.0','end')
        self._clr_tv()
        self.sv.set('Listo.')
        self._lnos()


if __name__ == '__main__':
    root = tk.Tk()
    App(root)
    root.mainloop()
