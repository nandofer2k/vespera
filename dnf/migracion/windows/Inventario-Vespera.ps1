#requires -Version 5.1
<#
Inventario exploratorio de Véspera. Ejecutar como usuario normal.
Sólo consulta metadatos. Escribe un nuevo JSON en la carpeta del script.
No abre documentos ni ejecuta aplicaciones encontradas.
-Demo utiliza exclusivamente datos ficticios y verifica las transformaciones.
#>
[CmdletBinding()]
param(
    [switch]$Demo,
    [string]$SalidaDirectorio = $PSScriptRoot
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
$script:Avisos = New-Object 'System.Collections.Generic.List[string]'

function Add-Aviso([string]$Texto) {
    if ($script:Avisos.Count -lt 100 -and -not $script:Avisos.Contains($Texto)) {
        $script:Avisos.Add($Texto)
    }
}

function Get-Campo($Objeto, [string]$Nombre) {
    if ($null -eq $Objeto) { return $null }
    if ($Objeto -is [System.Collections.IDictionary]) {
        if ($Objeto.Contains($Nombre)) { return $Objeto[$Nombre] }
    } else {
        $prop = $Objeto.PSObject.Properties[$Nombre]
        if ($null -ne $prop) { return $prop.Value }
    }
    return $null
}

function Get-Texto($Valor) {
    if ($null -eq $Valor) { return '' }
    $texto = [string]$Valor
    if ($texto.Length -gt 8192) {
        Add-Aviso 'Un valor de metadatos superó 8192 caracteres y se recortó.'
        $texto = $texto.Substring(0, 8192)
    }
    return $texto
}

function Show-Texto($Valor) {
    # Evitar controles de terminal procedentes de nombres de aplicaciones.
    return ([regex]::Replace((Get-Texto $Valor), '[\p{Cc}\p{Cf}]', '?'))
}

function Get-ValoresRegistro($Clave, [string[]]$Nombres) {
    $result = [ordered]@{}
    foreach ($nombre in $Nombres) {
        $result[$nombre] = $Clave.GetValue(
            $nombre, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
    }
    return $result
}

function Convert-ProgramaRegistro($Datos, [string]$Ambito, [string]$Vista, [string]$Clave) {
    $nombre = Get-Texto (Get-Campo $Datos 'DisplayName')
    if ([string]::IsNullOrWhiteSpace($nombre)) { return }
    $system = (Get-Texto (Get-Campo $Datos 'SystemComponent')) -eq '1'
    $parent = Get-Texto (Get-Campo $Datos 'ParentKeyName')
    $release = Get-Texto (Get-Campo $Datos 'ReleaseType')
    $grupo = 'candidata'
    $motivo = 'Entrada con nombre en el Registro; puede ser residual y necesita verificación.'
    if ($system -or $parent -or $release) {
        $grupo = 'componente_o_actualizacion'
        $motivo = 'La entrada declara SystemComponent, ParentKeyName o ReleaseType; clasificación orientativa.'
    }
    return [pscustomobject][ordered]@{
        nombre = $nombre
        version = Get-Texto (Get-Campo $Datos 'DisplayVersion')
        editor = Get-Texto (Get-Campo $Datos 'Publisher')
        ruta_instalacion_declarada = Get-Texto (Get-Campo $Datos 'InstallLocation')
        evidencia = 'registro_uninstall'
        ambito = $Ambito
        vista_registro = $Vista
        clave_registro = $Clave
        compatibilidad = 'no_evaluada'
        clasificacion = [ordered]@{ grupo = $grupo; motivo = $motivo }
        metadatos = [ordered]@{
            SystemComponent = $system
            ParentKeyName = $parent
            ReleaseType = $release
        }
    }
}

function Get-ProgramasRegistro {
    $path = 'Software\Microsoft\Windows\CurrentVersion\Uninstall'
    $views = @([Microsoft.Win32.RegistryView]::Registry32)
    if ([Environment]::Is64BitOperatingSystem) {
        $views = @([Microsoft.Win32.RegistryView]::Registry64, [Microsoft.Win32.RegistryView]::Registry32)
    }
    foreach ($hive in @([Microsoft.Win32.RegistryHive]::LocalMachine, [Microsoft.Win32.RegistryHive]::CurrentUser)) {
        foreach ($view in $views) {
            $base = $null
            $uninstall = $null
            try {
                $base = [Microsoft.Win32.RegistryKey]::OpenBaseKey($hive, $view)
                $uninstall = $base.OpenSubKey($path, $false)
                if ($null -eq $uninstall) { continue }
                $keys = @($uninstall.GetSubKeyNames() | Sort-Object)
                if ($keys.Count -gt 5000) { Add-Aviso "Listado parcial en $hive/${view}: límite de 5000 entradas." }
                foreach ($name in ($keys | Select-Object -First 5000)) {
                    $key = $null
                    try {
                        $key = $uninstall.OpenSubKey($name, $false)
                        if ($null -eq $key) { continue }
                        $data = Get-ValoresRegistro $key @(
                            'DisplayName', 'DisplayVersion', 'Publisher', 'InstallLocation',
                            'SystemComponent', 'ParentKeyName', 'ReleaseType')
                        Convert-ProgramaRegistro $data ([string]$hive) ([string]$view) ($path + '\' + $name)
                    } catch {
                        Add-Aviso "No se pudo leer una entrada en $hive/$view. El inventario puede estar incompleto."
                    } finally {
                        if ($null -ne $key) { $key.Dispose() }
                    }
                }
            } catch {
                Add-Aviso "No se pudo consultar el Registro en $hive/$view."
            } finally {
                if ($null -ne $uninstall) { $uninstall.Dispose() }
                if ($null -ne $base) { $base.Dispose() }
            }
        }
    }
}

function Convert-PaqueteAppx($Paquete) {
    $framework = (Get-Campo $Paquete 'IsFramework') -eq $true
    $resource = (Get-Campo $Paquete 'IsResourcePackage') -eq $true
    $grupo = 'paquete_appx_por_revisar'
    if ($framework -or $resource) { $grupo = 'dependencia_appx' }
    return [pscustomobject][ordered]@{
        nombre = Get-Texto (Get-Campo $Paquete 'Name')
        version = Get-Texto (Get-Campo $Paquete 'Version')
        editor = Get-Texto (Get-Campo $Paquete 'Publisher')
        identidad_paquete = Get-Texto (Get-Campo $Paquete 'PackageFullName')
        arquitectura = Get-Texto (Get-Campo $Paquete 'Architecture')
        evidencia = 'get_appxpackage_usuario_actual'
        ambito = 'usuario_actual'
        compatibilidad = 'no_evaluada'
        clasificacion = [ordered]@{
            grupo = $grupo
            motivo = 'Metadatos del paquete: no equivalen a compatibilidad con Linux o Bottles.'
        }
        metadatos = [ordered]@{ IsFramework = $framework; IsResourcePackage = $resource }
    }
}

function Get-PaquetesUsuario {
    try {
        if ($null -eq (Get-Command Get-AppxPackage -ErrorAction SilentlyContinue)) {
            Add-Aviso 'Get-AppxPackage no está disponible; se omitieron esos paquetes.'
            return
        }
        # No usa AllUsers: se consulta únicamente el perfil que ejecuta el script.
        $paquetes = @(Get-AppxPackage -ErrorAction Stop)
        if ($paquetes.Count -gt 5000) { Add-Aviso 'Paquetes Appx: listado limitado a 5000 entradas.' }
        foreach ($paquete in ($paquetes | Select-Object -First 5000)) {
            Convert-PaqueteAppx $paquete
        }
    } catch {
        Add-Aviso 'No se pudieron consultar los paquetes Appx del usuario; consulta incompleta.'
    }
}

function Convert-Carpeta([string]$Categoria, [string]$Ruta, [string]$Evidencia) {
    $path = Get-Texto $Ruta
    if ([string]::IsNullOrWhiteSpace($path)) { return }
    # Sólo expansión de texto. No se comprueba existencia ni se accede a UNC/OneDrive.
    return [pscustomobject][ordered]@{
        categoria = $Categoria
        ruta = [Environment]::ExpandEnvironmentVariables($path)
        evidencia = $Evidencia
        disponibilidad = 'no_comprobada'
        contenido = 'no_examinado'
    }
}

function Get-CarpetasUsuario {
    $mapping = [ordered]@{
        documentos = 'Personal'
        imagenes = 'My Pictures'
        escritorio = 'Desktop'
        descargas = '{374DE290-123F-4565-9164-39C4925E467B}'
        musica = 'My Music'
        videos = 'My Video'
    }
    $key = $null
    $base = $null
    try {
        $base = [Microsoft.Win32.RegistryKey]::OpenBaseKey(
            [Microsoft.Win32.RegistryHive]::CurrentUser, [Microsoft.Win32.RegistryView]::Default)
        $key = $base.OpenSubKey('Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders', $false)
        if ($null -eq $key) {
            Add-Aviso 'No se encontró User Shell Folders. No se inventaron rutas predeterminadas.'
        } else {
            foreach ($category in $mapping.Keys) {
                $raw = $key.GetValue($mapping[$category], $null,
                    [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
                if ($null -eq $raw) {
                    Add-Aviso "No se encontró la ruta configurada de $category."
                } else {
                    Convert-Carpeta $category (Get-Texto $raw) 'registro_user_shell_folders'
                }
            }
        }
    } catch {
        Add-Aviso 'No se pudo completar la consulta de las carpetas configuradas.'
    } finally {
        if ($null -ne $key) { $key.Dispose() }
        if ($null -ne $base) { $base.Dispose() }
    }
    $seen = @{}
    foreach ($variable in @('OneDrive', 'OneDriveConsumer', 'OneDriveCommercial')) {
        $value = [Environment]::GetEnvironmentVariable($variable)
        if ($value -and -not $seen.ContainsKey($value)) {
            $seen[$value] = $true
            Convert-Carpeta 'nube_por_comprobar' $value ('variable_' + $variable)
        }
    }
}

function Get-Sistema {
    try {
        $osInfo = Get-CimInstance -ClassName Win32_OperatingSystem -Property @('Caption', 'Version', 'BuildNumber', 'OSArchitecture') -ErrorAction Stop
        return [ordered]@{
            familia = 'windows'
            NAME = [string]$osInfo.Caption
            VERSION_ID = [string]$osInfo.Version
            compilacion = [string]$osInfo.BuildNumber
            arquitectura = [string]$osInfo.OSArchitecture
            evidencia = 'Win32_OperatingSystem'
        }
    } catch {
        Add-Aviso 'No se pudo consultar la identificación de Windows mediante CIM.'
        return [ordered]@{ familia = 'windows'; NAME = 'Windows (edición no determinada)' }
    }
}

function New-Informe($Sistema, $Usuario, [object[]]$Carpetas, [object[]]$Apps, [bool]$EsDemo) {
    $groups = [ordered]@{}
    foreach ($group in @('candidata', 'componente_o_actualizacion', 'paquete_appx_por_revisar', 'dependencia_appx')) {
        $groups[$group] = @($Apps | Where-Object { $_.clasificacion.grupo -eq $group }).Count
    }
    return [pscustomobject][ordered]@{
        version = '0.1-windows'
        modo = 'inventario_sin_transferencia'
        simulacion = $EsDemo
        sistema = $Sistema
        usuarios = @([pscustomobject][ordered]@{
            nombre = $Usuario.nombre
            ruta = $Usuario.ruta
            evidencia = 'perfil_de_la_sesion_actual'
            carpetas = @($Carpetas)
        })
        aplicaciones = @($Apps)
        resumen_aplicaciones = [ordered]@{
            total_entradas = $Apps.Count
            grupos = $groups
            programas_unicos = $null
        }
        avisos = @($script:Avisos.ToArray())
        limites = @(
            'Sólo perfil actual; no se leen datos ni aplicaciones privadas de otros usuarios.',
            'Registro y Appx son evidencias parciales; pueden existir duplicados y entradas residuales.',
            'No se leen documentos, fotos, contraseñas, cookies, licencias ni credenciales.',
            'No se recorren carpetas, comprueba existencia, calcula tamaño ni descarga contenido OneDrive.',
            'No se detectan todas las apps portables, juegos, cuentas en línea o bibliotecas adicionales.',
            'No se determina disponibilidad de archivos, estado BitLocker ni permisos para copiarlos.',
            'No se evalúa compatibilidad, instala software ni configura Bottles.',
            'Las vistas 32/64 del Registro pueden repetir entradas; no indican necesariamente arquitectura del programa.',
            'El único archivo creado por el script es este informe; se conserva todo el origen.',
            'La consulta Appx predeterminada cubre Main y Framework; no es un listado de todos los tipos de paquetes.'
        )
    }
}

function Test-Demo {
    $raw = [ordered]@{
        DisplayName = 'Editor de imágenes ficticio'
        DisplayVersion = '1.2'
        Publisher = 'Ejemplo'
        InstallLocation = 'C:\Ejemplo'
        UninstallString = 'NO_EJECUTAR_NI_EXPORTAR'
    }
    $app = Convert-ProgramaRegistro $raw 'CurrentUser' 'Registry64' 'Ejemplo'
    $raw2 = [ordered]@{ DisplayName = 'Componente ficticio'; SystemComponent = 1 }
    $component = Convert-ProgramaRegistro $raw2 'LocalMachine' 'Registry32' 'Ejemplo2'
    $framework = Convert-PaqueteAppx ([pscustomobject]@{
        Name = 'Framework.Ficticio'; Version = '1.0'; IsFramework = $true
    })
    $pack = Convert-PaqueteAppx ([pscustomobject]@{ Name = 'Aplicacion.Ficticia'; Version = '1.0' })
    $folders = @(Convert-Carpeta 'documentos' 'C:\Users\demo\Documentos' 'simulacion')
    $report = New-Informe ([ordered]@{ familia = 'windows'; NAME = 'Windows ficticio' }) `
        ([pscustomobject]@{ nombre = 'demo'; ruta = 'C:\Users\demo' }) `
        $folders @($app, $component, $framework, $pack) $true
    if ($app.clasificacion.grupo -ne 'candidata') { throw 'Demo: clasificación de programa incorrecta.' }
    if ($component.clasificacion.grupo -ne 'componente_o_actualizacion') { throw 'Demo: clasificación de componente incorrecta.' }
    if ($framework.clasificacion.grupo -ne 'dependencia_appx') { throw 'Demo: clasificación de dependencia incorrecta.' }
    if ($pack.clasificacion.grupo -ne 'paquete_appx_por_revisar') { throw 'Demo: clasificación Appx incorrecta.' }
    if (@(Convert-ProgramaRegistro @{} 'CurrentUser' 'Registry64' 'Vacio').Count -ne 0) {
        throw 'Demo: se aceptó una entrada sin nombre.'
    }
    $serialized = ConvertTo-Json -InputObject @($report) -Depth 10
    if ($serialized.Contains('NO_EJECUTAR_NI_EXPORTAR')) { throw 'Demo: se exportó un campo no permitido.' }
    $roundtrip = @($serialized | ConvertFrom-Json)
    if ($roundtrip[0].aplicaciones.Count -ne 4 -or $roundtrip[0].usuarios[0].carpetas.Count -ne 1) {
        throw 'Demo: la estructura JSON cambió.'
    }
    if ($roundtrip[0].aplicaciones[0].nombre -ne 'Editor de imágenes ficticio') {
        throw 'Demo: nombre alterado en JSON.'
    }
    if ((Show-Texto ("a" + [char]27 + "b")) -ne 'a?b') { throw 'Demo: control de terminal sin filtrar.' }
    return $report
}

try {
    if (-not $Demo -and [Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
        throw 'El inventario real requiere Windows. Usa -Demo para datos ficticios.'
    }
    if (-not [IO.Directory]::Exists($SalidaDirectorio)) {
        throw 'La carpeta de salida no existe. Extrae primero el ZIP y ejecuta el script extraído.'
    }
    if ($Demo) {
        Write-Host 'Véspera Migración — simulación y comprobaciones con datos ficticios.'
        $report = Test-Demo
        Write-Host 'Comprobaciones de la demo correctas.'
    } else {
        Write-Host '1/4 Consultando la versión de Windows...'
        $system = Get-Sistema
        Write-Host '2/4 Consultando las rutas configuradas del usuario...'
        $folders = @(Get-CarpetasUsuario)
        Write-Host '3/4 Consultando programas registrados (32/64 bits)...'
        $apps = @(Get-ProgramasRegistro)
        Write-Host '4/4 Consultando paquetes Appx del usuario actual...'
        $apps += @(Get-PaquetesUsuario)
        $user = [pscustomobject]@{ nombre = $env:USERNAME; ruta = $env:USERPROFILE }
        $report = New-Informe $system $user $folders $apps $false
    }
    $json = ConvertTo-Json -InputObject @($report) -Depth 10
    $prefix = 'vespera-inventario-windows'
    if ($Demo) { $prefix = 'vespera-demo-windows' }
    $filename = '{0}-{1}-{2}.json' -f $prefix, (Get-Date -Format 'yyyyMMdd-HHmmss'), ([guid]::NewGuid().ToString('N').Substring(0,8))
    $output = [IO.Path]::Combine([IO.Path]::GetFullPath($SalidaDirectorio), $filename)
    # CreateNew rechaza sobrescrituras incluso si existiera una colisión de nombre.
    $stream = [IO.File]::Open($output, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes($json)
        $stream.Write($bytes, 0, $bytes.Length)
        $stream.Flush()
    } finally { $stream.Dispose() }
    Write-Host ''
    Write-Host ('Sistema: ' + (Show-Texto $report.sistema.NAME))
    Write-Host ('Carpetas/rutas declaradas: ' + $report.usuarios[0].carpetas.Count)
    Write-Host ('Entradas de programas y paquetes: ' + $report.aplicaciones.Count)
    foreach ($item in $report.resumen_aplicaciones.grupos.GetEnumerator()) {
        Write-Host (' - ' + $item.Key + ': ' + $item.Value)
    }
    foreach ($warning in $report.avisos) { Write-Host ('Aviso: ' + (Show-Texto $warning)) }
    Write-Host ('Informe guardado: ' + (Show-Texto $output))
    Write-Host 'Terminado. No se copiaron archivos personales ni se evaluó compatibilidad.'
} catch {
    Write-Error ('No se pudo completar el inventario: ' + (Show-Texto $_.Exception.Message)) -ErrorAction Continue
    exit 1
}
