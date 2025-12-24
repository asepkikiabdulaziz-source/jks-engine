"""
Script Helper untuk Testing JKS Engine
Membantu melakukan testing dasar dengan mudah
"""

import sys
import requests
import json
from typing import Optional, Dict, Any

BASE_URL = "http://localhost:8000"
API_BASE = f"{BASE_URL}/api"


def print_success(message: str) -> None:
    """Print success message"""
    print(f"✅ {message}")


def print_error(message: str) -> None:
    """Print error message"""
    print(f"❌ {message}")


def print_info(message: str) -> None:
    """Print info message"""
    print(f"ℹ️  {message}")


def test_health_check() -> bool:
    """Test health check endpoint"""
    print_info("Testing health check endpoint...")
    try:
        response = requests.get(f"{BASE_URL}/api/health", timeout=5)
        if response.status_code == 200:
            data = response.json()
            print_success(f"Health check passed: {data.get('status', 'unknown')}")
            print(f"   Version: {data.get('version', 'unknown')}")
            print(f"   Environment: {data.get('environment', 'unknown')}")
            return True
        else:
            print_error(f"Health check failed: Status {response.status_code}")
            return False
    except requests.exceptions.ConnectionError:
        print_error("Cannot connect to server. Is backend running?")
        print_info("Start backend with: python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000")
        return False
    except Exception as e:
        print_error(f"Health check error: {str(e)}")
        return False


def test_login(email_or_code: str, password: str) -> Optional[str]:
    """Test login endpoint"""
    print_info(f"Testing login with: {email_or_code}")
    try:
        response = requests.post(
            f"{API_BASE}/auth/login",
            json={
                "user_input": email_or_code,
                "password": password
            },
            timeout=10
        )
        
        if response.status_code == 200:
            data = response.json()
            token = data.get("access_token")
            if token:
                print_success("Login successful!")
                print(f"   Token: {token[:50]}...")
                user = data.get("user", {})
                if user:
                    print(f"   User: {user.get('full_name', 'Unknown')}")
                    print(f"   Role: {user.get('role', 'Unknown')}")
                return token
            else:
                print_error("Login response missing access_token")
                return None
        else:
            error_data = response.json() if response.content else {}
            error_msg = error_data.get("message", error_data.get("detail", f"Status {response.status_code}"))
            print_error(f"Login failed: {error_msg}")
            return None
    except requests.exceptions.ConnectionError:
        print_error("Cannot connect to server. Is backend running?")
        return None
    except Exception as e:
        print_error(f"Login error: {str(e)}")
        return None


def test_get_current_user(token: str) -> bool:
    """Test get current user endpoint"""
    print_info("Testing get current user endpoint...")
    try:
        response = requests.get(
            f"{API_BASE}/auth/me",
            headers={"Authorization": f"Bearer {token}"},
            timeout=5
        )
        
        if response.status_code == 200:
            data = response.json()
            user = data.get("user", {})
            print_success("Get current user successful!")
            print(f"   ID: {user.get('id', 'Unknown')}")
            print(f"   Login Code: {user.get('login_code', 'Unknown')}")
            print(f"   Full Name: {user.get('full_name', 'Unknown')}")
            print(f"   Role: {user.get('role', 'Unknown')}")
            return True
        else:
            error_data = response.json() if response.content else {}
            error_msg = error_data.get("message", error_data.get("detail", f"Status {response.status_code}"))
            print_error(f"Get current user failed: {error_msg}")
            return False
    except Exception as e:
        print_error(f"Get current user error: {str(e)}")
        return False


def test_regions(token: str) -> bool:
    """Test get regions endpoint"""
    print_info("Testing get regions endpoint...")
    try:
        response = requests.get(
            f"{API_BASE}/auth/regions",
            headers={"Authorization": f"Bearer {token}"},
            timeout=5
        )
        
        if response.status_code == 200:
            data = response.json()
            regions = data.get("regions", [])
            print_success(f"Get regions successful! Found {len(regions)} regions")
            if regions:
                print(f"   Sample: {regions[0].get('region_name', 'Unknown')}")
            return True
        else:
            error_data = response.json() if response.content else {}
            error_msg = error_data.get("message", error_data.get("detail", f"Status {response.status_code}"))
            print_error(f"Get regions failed: {error_msg}")
            return False
    except Exception as e:
        print_error(f"Get regions error: {str(e)}")
        return False


def main():
    """Main testing function"""
    print("=" * 60)
    print("🧪 JKS Engine Testing Helper")
    print("=" * 60)
    print()
    
    # Test 1: Health Check
    print("TEST 1: Health Check")
    print("-" * 60)
    if not test_health_check():
        print()
        print("❌ Health check failed. Please start backend server first.")
        print("   Command: python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000")
        sys.exit(1)
    print()
    
    # Test 2: Login (if credentials provided)
    if len(sys.argv) >= 3:
        email_or_code = sys.argv[1]
        password = sys.argv[2]
        
        print("TEST 2: Login")
        print("-" * 60)
        token = test_login(email_or_code, password)
        print()
        
        if token:
            # Test 3: Get Current User
            print("TEST 3: Get Current User")
            print("-" * 60)
            test_get_current_user(token)
            print()
            
            # Test 4: Get Regions
            print("TEST 4: Get Regions")
            print("-" * 60)
            test_regions(token)
            print()
            
            print("=" * 60)
            print("✅ All tests completed!")
            print("=" * 60)
        else:
            print("❌ Login failed. Cannot continue with authenticated tests.")
            sys.exit(1)
    else:
        print("ℹ️  To test login, provide credentials:")
        print("   python test_helper.py <email_or_code> <password>")
        print()
        print("Example:")
        print("   python test_helper.py admin@company.com password123")
        print("   python test_helper.py R14 password123")


if __name__ == "__main__":
    main()

