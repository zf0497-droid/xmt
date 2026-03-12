#!/usr/bin/env python3
"""Test API endpoints."""

import requests

BASE_URL = "http://localhost:8000"

# Test authors API
print("Testing /api/authors...")
response = requests.get(f"{BASE_URL}/api/authors?page=1&page_size=5")
print(f"Status: {response.status_code}")
if response.status_code == 200:
    data = response.json()
    print(f"Total authors: {data.get('total')}")
    print(f"Items returned: {len(data.get('items', []))}")
    if data.get('items'):
        print(f"Sample: {data['items'][0].get('nickname')}")
else:
    print(f"Error: {response.text}")

print("\nTesting /api/videos...")
response = requests.get(f"{BASE_URL}/api/videos?page=1&page_size=5")
print(f"Status: {response.status_code}")
if response.status_code == 200:
    data = response.json()
    print(f"Total videos: {data.get('total')}")
    print(f"Items returned: {len(data.get('items', []))}")
else:
    print(f"Error: {response.text}")
