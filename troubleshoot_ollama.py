#!/usr/bin/env python3
"""
Ollama Troubleshooting Script
Analyzes the ollama_debug.log and performs diagnostic tests
"""

import os
import sys
import json
import re
from datetime import datetime
from pathlib import Path
from ollama import Client as OllamaClient
import httpx

def analyze_log_file(log_path):
    """Analyze the ollama_debug.log file for issues"""
    print("=" * 80)
    print("ANALYZING OLLAMA DEBUG LOG")
    print("=" * 80)
    
    if not os.path.exists(log_path):
        print(f"❌ Log file not found: {log_path}")
        return None
    
    issues = []
    successes = []
    models_used = set()
    errors = []
    
    with open(log_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    
    for i, line in enumerate(lines):
        # Track models used
        if "Model: " in line:
            model_match = re.search(r"Model: ([^\s]+)", line)
            if model_match:
                models_used.add(model_match.group(1))
        
        # Track errors
        if "ERROR" in line:
            errors.append((i+1, line.strip()))
            if "memory" in line.lower() or "system memory" in line.lower():
                issues.append({
                    'type': 'memory_error',
                    'line': i+1,
                    'message': line.strip()
                })
        
        # Track successes
        if "SUCCESS" in line and "OLLAMA_FN CALL END" in line:
            successes.append(i+1)
    
    print(f"\n📊 Summary:")
    print(f"   Total log lines: {len(lines)}")
    print(f"   Success operations: {len(successes)}")
    print(f"   Error operations: {len(errors)}")
    print(f"   Memory errors: {len([i for i in issues if i['type'] == 'memory_error'])}")
    print(f"   Models used: {', '.join(sorted(models_used))}")
    
    if issues:
        print(f"\n⚠️  Issues Found:")
        for issue in issues:
            print(f"   Line {issue['line']}: {issue['message']}")
    
    return {
        'models_used': models_used,
        'issues': issues,
        'errors': errors,
        'successes': successes
    }

def test_ollama_connection(host="http://host.docker.internal:11434"):
    """Test connection to Ollama server"""
    print("\n" + "=" * 80)
    print("TESTING OLLAMA CONNECTION")
    print("=" * 80)
    
    try:
        client = OllamaClient(host=host)
        print(f"✓ Connecting to {host}...")
        
        # Test basic connection
        models = client.list()
        print(f"✓ Connection successful!")
        print(f"✓ Available models: {len(models.models)}")
        
        return True, models
    except httpx.ConnectError as e:
        print(f"❌ Connection failed: {e}")
        print(f"   Make sure Ollama is running and accessible at {host}")
        return False, None
    except Exception as e:
        print(f"❌ Unexpected error: {type(e).__name__}: {e}")
        return False, None

def check_available_models(client):
    """List and analyze available models"""
    print("\n" + "=" * 80)
    print("AVAILABLE MODELS")
    print("=" * 80)
    
    try:
        models = client.list()
        
        if not models.models:
            print("⚠️  No models available. You may need to pull models.")
            return []
        
        model_info = []
        for model in models.models:
            size_gb = model.size / (1024**3) if model.size else 0
            params = model.details.parameter_size if model.details else "Unknown"
            quant = model.details.quantization_level if model.details else "Unknown"
            
            model_info.append({
                'name': model.model,
                'size_gb': size_gb,
                'parameters': params,
                'quantization': quant,
                'modified': model.modified_at
            })
            
            print(f"\n📦 {model.model}")
            print(f"   Size: {size_gb:.2f} GB")
            print(f"   Parameters: {params}")
            print(f"   Quantization: {quant}")
            print(f"   Modified: {model.modified_at}")
        
        # Sort by size
        model_info.sort(key=lambda x: x['size_gb'])
        
        print(f"\n📊 Model Summary (sorted by size):")
        for m in model_info:
            print(f"   {m['name']:30} {m['size_gb']:6.2f} GB  {m['parameters']}")
        
        return model_info
    except Exception as e:
        print(f"❌ Error listing models: {e}")
        return []

def test_model_loading(client, model_name):
    """Test if a model can be loaded"""
    print(f"\n🧪 Testing model: {model_name}")
    
    try:
        # Try a simple chat request
        response = client.chat(
            model=model_name,
            messages=[{'role': 'user', 'content': 'Say "test"'}],
            stream=False
        )
        print(f"   ✓ Model loaded successfully")
        print(f"   ✓ Response: {response['message']['content'][:50]}...")
        return True
    except Exception as e:
        error_str = str(e).lower()
        if "memory" in error_str or "system memory" in error_str:
            print(f"   ❌ Memory error: Model requires more memory than available")
        elif "404" in str(e) or "not found" in error_str:
            print(f"   ❌ Model not found")
        else:
            print(f"   ❌ Error: {e}")
        return False

def check_system_resources():
    """Check system resources (if possible)"""
    print("\n" + "=" * 80)
    print("SYSTEM RESOURCES")
    print("=" * 80)
    
    try:
        import psutil
        memory = psutil.virtual_memory()
        print(f"   Total RAM: {memory.total / (1024**3):.2f} GB")
        print(f"   Available RAM: {memory.available / (1024**3):.2f} GB")
        print(f"   Used RAM: {memory.used / (1024**3):.2f} GB ({memory.percent}%)")
        
        if memory.available < 4 * (1024**3):  # Less than 4GB available
            print(f"   ⚠️  Warning: Low available memory. Large models may fail.")
        
        return memory
    except ImportError:
        print("   ℹ️  psutil not available. Install with: pip install psutil")
        return None
    except Exception as e:
        print(f"   ⚠️  Could not check system resources: {e}")
        return None

def generate_recommendations(analysis, models_info, connection_ok):
    """Generate troubleshooting recommendations"""
    print("\n" + "=" * 80)
    print("RECOMMENDATIONS")
    print("=" * 80)
    
    recommendations = []
    
    if not connection_ok:
        recommendations.append({
            'priority': 'HIGH',
            'issue': 'Cannot connect to Ollama',
            'solution': [
                '1. Ensure Ollama is running on your system',
                '2. Check if Ollama is accessible at http://localhost:11434',
                '3. If running in Docker, verify host.docker.internal is accessible',
                '4. Check firewall settings'
            ]
        })
    
    memory_errors = [i for i in analysis['issues'] if i['type'] == 'memory_error'] if analysis else []
    if memory_errors:
        recommendations.append({
            'priority': 'HIGH',
            'issue': 'Memory errors with large models',
            'solution': [
                '1. Use smaller models (e.g., llama3.2:3b, mistral:latest)',
                '2. Close other memory-intensive applications',
                '3. Consider using quantized models (Q4_K_M, Q4_0)',
                '4. If using GPU, ensure sufficient VRAM',
                '5. Check Docker memory limits if running in containers'
            ]
        })
    
    if models_info:
        large_models = [m for m in models_info if m['size_gb'] > 8]
        if large_models:
            recommendations.append({
                'priority': 'MEDIUM',
                'issue': 'Large models detected',
                'solution': [
                    f'Large models found: {", ".join([m["name"] for m in large_models])}',
                    'These may cause memory issues on systems with <16GB RAM',
                    'Consider using smaller alternatives or increasing system memory'
                ]
            })
    
    if analysis and analysis['models_used']:
        failed_models = [m for m in analysis['models_used'] if 'deepseek-r1:14b' in m]
        if failed_models:
            recommendations.append({
                'priority': 'MEDIUM',
                'issue': 'Specific model failures',
                'solution': [
                    'deepseek-r1:14b requires significant memory',
                    'Switch to a smaller model in config.ini:',
                    '  - llama3.2:3b (recommended for low memory)',
                    '  - mistral:latest (good balance)',
                    '  - qwen3:4b (alternative)'
                ]
            })
    
    for rec in recommendations:
        print(f"\n🔴 Priority: {rec['priority']}")
        print(f"   Issue: {rec['issue']}")
        print(f"   Solutions:")
        for solution in rec['solution']:
            print(f"      {solution}")
    
    if not recommendations:
        print("\n✅ No major issues detected. System appears to be working correctly.")
    
    return recommendations

def main():
    """Main troubleshooting function"""
    print("\n" + "=" * 80)
    print("OLLAMA TROUBLESHOOTING REPORT")
    print(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
    
    # Determine log path
    script_dir = Path(__file__).parent
    log_path = script_dir / ".logs" / "ollama_debug.log"
    
    # Analyze log file
    analysis = analyze_log_file(str(log_path))
    
    # Test connection
    # Try different hosts
    hosts_to_try = [
        "http://host.docker.internal:11434",
        "http://localhost:11434",
        "http://127.0.0.1:11434"
    ]
    
    connection_ok = False
    client = None
    models_info = []
    
    for host in hosts_to_try:
        print(f"\n🔍 Trying host: {host}")
        connection_ok, models = test_ollama_connection(host)
        if connection_ok:
            client = OllamaClient(host=host)
            models_info = check_available_models(client)
            break
    
    # Check system resources
    memory = check_system_resources()
    
    # Test problematic models if found
    if analysis and analysis['models_used']:
        print("\n" + "=" * 80)
        print("TESTING MODELS")
        print("=" * 80)
        
        # Test models that had errors
        problematic_models = [m for m in analysis['models_used'] if 'deepseek-r1:14b' in m or '14b' in m]
        working_models = [m for m in analysis['models_used'] if m not in problematic_models]
        
        if client:
            for model in problematic_models[:2]:  # Test up to 2 problematic models
                test_model_loading(client, model)
            
            # Test a working model for comparison
            if working_models:
                test_model_loading(client, working_models[0])
    
    # Generate recommendations
    recommendations = generate_recommendations(analysis, models_info, connection_ok)
    
    # Final summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    
    if connection_ok:
        print("✅ Ollama connection: OK")
    else:
        print("❌ Ollama connection: FAILED")
    
    if models_info:
        print(f"✅ Available models: {len(models_info)}")
    else:
        print("⚠️  No models available")
    
    if analysis:
        error_count = len(analysis['errors'])
        if error_count == 0:
            print("✅ No errors in recent log")
        else:
            print(f"⚠️  Errors in log: {error_count}")
    
    print("\n" + "=" * 80)
    print("Troubleshooting complete!")
    print("=" * 80 + "\n")

if __name__ == "__main__":
    main()

