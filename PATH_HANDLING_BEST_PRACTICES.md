# Path Handling Best Practices for Tauri + Python Integration

**Date**: 2025-10-10
**Context**: Lessons learned from resolving Windows Error 267

---

## Executive Summary

This guide documents best practices for handling file paths when integrating Tauri (Rust) applications with Python subprocesses, with special attention to Windows platform quirks.

**Key Takeaway**: Windows UNC paths (`\\?\C:\...`) created by `std::fs::canonicalize()` are incompatible with Python's `subprocess` module. Use standard absolute paths instead.

---

## Table of Contents

1. [Cross-Platform Path Principles](#cross-platform-path-principles)
2. [Tauri-Python Path Communication](#tauri-python-path-communication)
3. [Windows-Specific Considerations](#windows-specific-considerations)
4. [Path Validation Patterns](#path-validation-patterns)
5. [Error Handling](#error-handling)
6. [Testing Guidelines](#testing-guidelines)

---

## Cross-Platform Path Principles

### ✅ DO: Use PathBuf and Path Types

```rust
use std::path::{Path, PathBuf};

// Good: Type-safe path handling
let base_dir = PathBuf::from("/path/to/project");
let plugin_dir = base_dir.join("python_plugin");

// Bad: String concatenation
let plugin_dir = "/path/to/project".to_string() + "/python_plugin";
```

**Why**: `PathBuf` handles platform-specific separators automatically.

### ✅ DO: Use `.join()` for Path Construction

```rust
// Good: Platform-agnostic joining
let path = base.join("subdir").join("file.txt");

// Bad: Manual separator handling
let path = format!("{}\\subdir\\file.txt", base);  // Breaks on Unix
```

**Why**: `.join()` uses the correct separator (`\` on Windows, `/` on Unix).

### ❌ DON'T: Use `canonicalize()` for Paths Passed to External Programs

```rust
// BAD: Creates UNC paths on Windows that Python can't handle
let plugin_dir = path.canonicalize()?;
subprocess::Command::new("python").current_dir(&plugin_dir); // ERROR 267 on Windows

// GOOD: Use already-absolute paths
let plugin_dir = project_root.join("python_plugin");
subprocess::Command::new("python").current_dir(&plugin_dir); // Works everywhere
```

**Why**:
- Windows: `canonicalize()` returns `\\?\C:\...` (UNC format)
- Python subprocess rejects UNC paths as working directories
- Other programs may also have issues with UNC paths

### When to Use `canonicalize()`

✅ **Safe to use**:
- Resolving symbolic links
- Internal Rust file operations (`std::fs::read`, `std::fs::write`)
- Comparing paths for equality
- Validating paths before internal operations

❌ **Not safe to use**:
- Passing paths to Python subprocess
- Passing paths to Node.js child_process
- Passing paths to any external program via CLI args
- Setting working directories for subprocesses

### Alternative: Strip UNC Prefix (If Canonicalize is Required)

```rust
fn strip_unc_prefix(path: PathBuf) -> PathBuf {
    #[cfg(windows)]
    {
        if let Some(path_str) = path.to_str() {
            if let Some(stripped) = path_str.strip_prefix(r"\\?\") {
                return PathBuf::from(stripped);
            }
        }
    }
    path
}

// Usage
let canonical = path.canonicalize()?;
let safe_path = strip_unc_prefix(canonical);
```

---

## Tauri-Python Path Communication

### Pattern 1: Subprocess Working Directory

```rust
use tokio::process::Command;

// ✅ CORRECT: Standard absolute path
let plugin_dir = project_root.join("python_plugin");

// Validate before using
if !plugin_dir.exists() || !plugin_dir.is_dir() {
    return Err("Plugin directory not found");
}

let child = Command::new("python")
    .arg("-m")
    .arg("my_module")
    .current_dir(&plugin_dir)  // Use standard path, not canonicalized
    .spawn()?;
```

### Pattern 2: Passing Paths as Arguments

```rust
// ✅ CORRECT: Convert to string for CLI args
let data_path = project_root.join("data");
let data_path_str = data_path.to_string_lossy();

let child = Command::new("python")
    .arg("script.py")
    .arg("--data-dir")
    .arg(data_path_str.as_ref())  // Pass as string argument
    .spawn()?;
```

**In Python**:
```python
import sys
from pathlib import Path

data_dir = Path(sys.argv[2])  # Receive as Path object
print(f"Data directory: {data_dir}")
print(f"Exists: {data_dir.exists()}")
```

### Pattern 3: JSON-RPC Communication

```rust
use serde_json::json;

let config = json!({
    "plugin_dir": plugin_dir.to_string_lossy(),
    "engine_path": engine_path.to_string_lossy(),
});

// Send to Python via stdin
let json_str = serde_json::to_string(&config)?;
stdin.write_all(json_str.as_bytes()).await?;
```

**In Python**:
```python
import json
from pathlib import Path

config = json.loads(input())
plugin_dir = Path(config["plugin_dir"])
engine_path = Path(config["engine_path"])
```

---

## Windows-Specific Considerations

### Understanding Windows Path Types

| Type | Format | Example | Use Case |
|------|--------|---------|----------|
| **Relative** | `dir\file.txt` | `python_plugin\main.py` | References from CWD |
| **Absolute** | `C:\dir\file.txt` | `C:\Users\...\plugin` | Standard absolute path |
| **UNC Network** | `\\server\share\file` | `\\fileserver\data\file.txt` | Network shares |
| **Extended UNC** | `\\?\C:\dir\file` | `\\?\C:\Very\Long\Path\...` | Long paths (>260 chars) |

### When Windows Creates UNC Paths

```rust
// These operations may return UNC paths on Windows:
let path1 = std::fs::canonicalize("relative/path")?;     // \\?\C:\absolute\path
let path2 = std::env::current_dir()?;                    // Usually C:\... but can be UNC

// These do NOT create UNC paths:
let path3 = PathBuf::from("C:\\absolute\\path");         // C:\absolute\path
let path4 = base.join("subdir");                         // Inherits base's format
```

### Detecting UNC Paths

```rust
fn is_unc_path(path: &Path) -> bool {
    #[cfg(windows)]
    {
        if let Some(s) = path.to_str() {
            return s.starts_with(r"\\?\") || s.starts_with(r"\\.\");
        }
    }
    false
}

// Usage
if is_unc_path(&plugin_dir) {
    log::warn!("UNC path detected, may cause issues with subprocess");
}
```

### Forward vs Backward Slashes

```rust
// Both work on Windows - PathBuf normalizes internally
let path1 = PathBuf::from("C:/Users/name/file.txt");  // Forward slashes
let path2 = PathBuf::from("C:\\Users\\name\\file.txt");  // Backward slashes

// When converting to string, Windows uses backslashes
assert_eq!(path1.to_string_lossy(), "C:\\Users\\name\\file.txt");
```

**Recommendation**: Use forward slashes in code for readability, let `PathBuf` handle conversion.

---

## Path Validation Patterns

### Pattern 1: Basic Validation

```rust
fn validate_directory(path: &Path) -> Result<(), String> {
    if !path.exists() {
        return Err(format!("Directory not found: {:?}", path));
    }

    if !path.is_dir() {
        return Err(format!("Path is not a directory: {:?}", path));
    }

    Ok(())
}

// Usage
validate_directory(&plugin_dir)?;
```

### Pattern 2: Validate + Logging

```rust
fn validate_and_log_directory(path: &Path, name: &str) -> Result<(), Error> {
    log::info!("{} path: {:?}", name, path);
    log::info!("{} exists: {}", name, path.exists());
    log::info!("{} is_dir: {}", name, path.is_dir());

    if !path.exists() {
        log::error!("{} directory not found", name);
        return Err(Error::NotFound(format!("{} not found: {:?}", name, path)));
    }

    if !path.is_dir() {
        log::error!("{} path is not a directory", name);
        return Err(Error::InvalidInput(format!("Not a directory: {:?}", path)));
    }

    #[cfg(windows)]
    if is_unc_path(path) {
        log::warn!("{} is a UNC path - may cause issues", name);
    }

    Ok(())
}
```

### Pattern 3: Check Permissions (Unix)

```rust
#[cfg(unix)]
fn check_directory_permissions(path: &Path) -> Result<(), Error> {
    use std::os::unix::fs::PermissionsExt;

    let metadata = path.metadata()?;
    let permissions = metadata.permissions();

    // Check read permission
    if permissions.mode() & 0o400 == 0 {
        return Err(Error::PermissionDenied("Directory not readable"));
    }

    // Check execute permission (needed to enter directory)
    if permissions.mode() & 0o100 == 0 {
        return Err(Error::PermissionDenied("Directory not executable"));
    }

    Ok(())
}
```

### Pattern 4: Validate File Executable (for Python/Engine binaries)

```rust
fn validate_executable(path: &Path) -> Result<(), Error> {
    if !path.exists() {
        return Err(Error::NotFound(format!("Executable not found: {:?}", path)));
    }

    if !path.is_file() {
        return Err(Error::InvalidInput(format!("Not a file: {:?}", path)));
    }

    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        let metadata = path.metadata()?;
        let permissions = metadata.permissions();

        if permissions.mode() & 0o111 == 0 {
            return Err(Error::PermissionDenied("File not executable"));
        }
    }

    #[cfg(windows)]
    {
        // On Windows, check file extension
        if let Some(ext) = path.extension() {
            if ext != "exe" && ext != "bat" && ext != "cmd" {
                log::warn!("Executable has unusual extension: {:?}", ext);
            }
        }
    }

    Ok(())
}
```

---

## Error Handling

### Pattern 1: Rich Error Context

```rust
use std::io;

fn spawn_python_subprocess(
    python_exe: &Path,
    working_dir: &Path,
) -> Result<Child, io::Error> {
    Command::new(python_exe)
        .current_dir(working_dir)
        .spawn()
        .map_err(|e| {
            // Log detailed context
            log::error!("Failed to spawn Python subprocess");
            log::error!("  Error: {}", e);
            log::error!("  OS Error Code: {:?}", e.raw_os_error());
            log::error!("  Python exe: {:?}", python_exe);
            log::error!("  Working dir: {:?}", working_dir);
            log::error!("  Working dir exists: {}", working_dir.exists());
            log::error!("  Working dir is_dir: {}", working_dir.is_dir());

            #[cfg(windows)]
            {
                if is_unc_path(working_dir) {
                    log::error!("  WARNING: UNC path detected!");
                    log::error!("  This may be causing the error");
                }
            }

            e  // Return original error
        })
}
```

### Pattern 2: Custom Error Types

```rust
use thiserror::Error;

#[derive(Error, Debug)]
pub enum PathError {
    #[error("Directory not found: {path:?}")]
    DirectoryNotFound { path: PathBuf },

    #[error("Path is not a directory: {path:?}")]
    NotADirectory { path: PathBuf },

    #[error("Executable not found: {path:?}")]
    ExecutableNotFound { path: PathBuf },

    #[error("Windows UNC path not supported: {path:?}")]
    UncPathNotSupported { path: PathBuf },

    #[error("IO error: {0}")]
    Io(#[from] io::Error),
}

// Usage
fn validate_plugin_dir(path: &Path) -> Result<(), PathError> {
    if !path.exists() {
        return Err(PathError::DirectoryNotFound {
            path: path.to_path_buf()
        });
    }

    #[cfg(windows)]
    if is_unc_path(path) {
        return Err(PathError::UncPathNotSupported {
            path: path.to_path_buf()
        });
    }

    Ok(())
}
```

### Pattern 3: Error Recovery

```rust
async fn get_python_executable() -> Result<PathBuf, Error> {
    // Try venv python first
    let venv_python = plugin_dir.join("venv").join("Scripts").join("python.exe");
    if venv_python.exists() {
        log::info!("Using venv Python: {:?}", venv_python);
        return Ok(venv_python);
    }

    // Try system Python
    let system_python = PathBuf::from("python");
    match Command::new(&system_python).arg("--version").output().await {
        Ok(output) if output.status.success() => {
            log::info!("Using system Python");
            return Ok(system_python);
        }
        _ => {}
    }

    // Try python3
    let python3 = PathBuf::from("python3");
    match Command::new(&python3).arg("--version").output().await {
        Ok(output) if output.status.success() => {
            log::info!("Using python3");
            return Ok(python3);
        }
        _ => {}
    }

    Err(Error::PythonNotFound)
}
```

---

## Testing Guidelines

### Unit Tests

```rust
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_path_joining() {
        let base = PathBuf::from("/project");
        let plugin_dir = base.join("python_plugin");

        assert_eq!(plugin_dir.to_string_lossy(), "/project/python_plugin");
    }

    #[test]
    fn test_unc_path_detection() {
        #[cfg(windows)]
        {
            let unc_path = PathBuf::from(r"\\?\C:\path");
            assert!(is_unc_path(&unc_path));

            let normal_path = PathBuf::from(r"C:\path");
            assert!(!is_unc_path(&normal_path));
        }
    }

    #[test]
    fn test_strip_unc_prefix() {
        #[cfg(windows)]
        {
            let unc_path = PathBuf::from(r"\\?\C:\Users\test");
            let stripped = strip_unc_prefix(unc_path);
            assert_eq!(stripped.to_string_lossy(), r"C:\Users\test");
        }
    }
}
```

### Integration Tests

```rust
#[tokio::test]
async fn test_python_subprocess_spawn() {
    let temp_dir = tempfile::tempdir().unwrap();
    let temp_path = temp_dir.path();

    // Create a simple Python script
    let script_path = temp_path.join("test.py");
    std::fs::write(&script_path, "print('Hello from Python')").unwrap();

    // Spawn Python subprocess
    let output = Command::new("python")
        .arg(&script_path)
        .current_dir(temp_path)  // Use temp dir as working directory
        .output()
        .await
        .unwrap();

    assert!(output.status.success());
    assert_eq!(
        String::from_utf8_lossy(&output.stdout).trim(),
        "Hello from Python"
    );
}
```

### Platform-Specific Tests

```rust
#[cfg(windows)]
#[test]
fn test_windows_paths() {
    let path = PathBuf::from(r"C:\Users\test");
    assert!(path.is_absolute());
    assert!(!is_unc_path(&path));
}

#[cfg(unix)]
#[test]
fn test_unix_paths() {
    let path = PathBuf::from("/home/test");
    assert!(path.is_absolute());
}
```

---

## Checklist for New Path Operations

When adding new path handling code, verify:

- [ ] Using `PathBuf`/`Path` types, not strings
- [ ] Using `.join()` for path construction
- [ ] NOT using `canonicalize()` for paths passed to external programs
- [ ] Validating paths exist before using them
- [ ] Logging path operations with full context
- [ ] Handling Windows UNC paths appropriately
- [ ] Testing on both Windows and Unix platforms
- [ ] Error messages include exact paths being used
- [ ] Considering both dev and production build scenarios

---

## Quick Reference

### ✅ Safe Operations

```rust
// Path construction
let path = base.join("subdir").join("file.txt");

// Validation
if path.exists() && path.is_file() { ... }

// String conversion for external programs
let path_str = path.to_string_lossy();

// Relative paths
let rel = path.strip_prefix(base)?;
```

### ❌ Dangerous Operations

```rust
// DON'T canonicalize for external programs
let path = path.canonicalize()?;  // Creates UNC on Windows
subprocess.current_dir(&path);     // ERROR 267

// DON'T concatenate with strings
let path = format!("{}\\{}", base, sub);  // Platform-specific

// DON'T assume path format
if path_str.contains("\\") { ... }  // Breaks on Unix
```

### 🔧 Recommended Pattern

```rust
// 1. Construct path
let plugin_dir = project_root.join("python_plugin");

// 2. Validate
if !plugin_dir.exists() {
    return Err("Directory not found");
}

if !plugin_dir.is_dir() {
    return Err("Not a directory");
}

// 3. Log
log::info!("Plugin directory: {:?}", plugin_dir);

// 4. Use (without canonicalize!)
let child = Command::new("python")
    .current_dir(&plugin_dir)
    .spawn()?;
```

---

## Additional Resources

- [Rust std::path documentation](https://doc.rust-lang.org/std/path/)
- [Windows Path Formats](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file)
- [Python subprocess documentation](https://docs.python.org/3/library/subprocess.html)
- [Tauri Path API](https://tauri.app/v1/api/js/path/)

---

**Created by**: Claude Code
**Date**: 2025-10-10
**Based on**: Error 267 investigation and resolution
