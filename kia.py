import requests
import json
from pydantic import BaseModel
from typing import Optional
from db_connection import get_connection

class Dealer(BaseModel):
    state: str
    city: str
    dealer_name: Optional[str]
    address: Optional[str]
    phone: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]

base_url = "https://www.kia.com/in/buy/find-a-dealer/result.html"
state_url=f"https://www.kia.com/api/kia2_in/findAdealer.getStateCity.do"

headers={
    "user-agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36"
}

#State and City Information
def get_state_city_data():
    response = requests.get(state_url, headers=headers)
    return response.json()["data"]["stateAndCity"]

#links for the city
def generate_city_links(states):
    city_links = []

    for state in states:
        state_name = state["val1"]["value"]
        state_key = state["val1"]["key"]

        for city in state["val2"]:
            city_name = city["value"]
            city_key = city["key"]

            link = f"{base_url}?state={state_key}&city={city_key}"

            city_links.append({
                "state": state_name,
                "city": city_name,
                "state_key": state_key,
                "city_key": city_key,
                "url": link
            })

    return city_links

#Location information from the city page
def get_dealers(state_key, city_key):
    url = "https://www.kia.com/api/kia2_in/findAdealer.getDealerList.do"

    params = {
        "state": state_key,
        "city": city_key,
        "searchType": "city",
        "page": "1"
    }

    headers = {
        "user-agent": "Mozilla/5.0",
        "referer": f"https://www.kia.com/in/buy/find-a-dealer/result.html?state={state_key}&city={city_key}",
        "x-requested-with": "XMLHttpRequest"
    }

    response = requests.get(url, params=params, headers=headers)

    print(response.url)      
    print(response.text)    

    return response.json()

def extract_dealers(data, state_name, city_name, state_key, city_key):
    dealers_list = []

    dealers = data.get("data", [])

    for d in dealers:
        dealer = {
            "state": state_name,
            "state_key": state_key,
            "city": city_name,
            "city_key": city_key,
            "dealer_name": d.get("dealerName"),
            "dealer_type": d.get("dealerType"),
            "address": " ".join(filter(None, [
                d.get("address1"),
                d.get("address2"),
                d.get("address3")
            ])),
            "phone": " / ".join(filter(None, [d.get("phone1"), d.get("phone2")])),
            "latitude": float(d["lat"]) if d.get("lat") else None,
            "longitude": float(d["lng"]) if d.get("lng") else None
        }

        dealers_list.append(dealer)

    return dealers_list

#insert state data
def insert_states(states):
    conn = get_connection()
    cursor = conn.cursor()

    query = """insert into states (state_name, state_key)
    values(%s, %s) on duplicate key update state_name=values(state_name)
    """

    values = [
        (s["val1"]["value"], s["val1"]["key"])
        for s in states
    ]

    cursor.executemany(query, values)
    conn.commit()

    cursor.close()
    conn.close()

#insert city data
def insert_cities(states):
    conn = get_connection()
    cursor = conn.cursor()

    for state in states:
        state_key = state["val1"]["key"]

        cursor.execute("SELECT id FROM states WHERE state_key=%s", (state_key,))
        state_id = cursor.fetchone()[0]

        for city in state["val2"]:
            query = """
            INSERT INTO cities (city_name, city_key, state_id)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE city_name=VALUES(city_name)
            """
    
            cursor.execute(query, (
                city["value"],
                city["key"],
                state_id
            ))
    conn.commit()
    cursor.close()
    conn.close()

#insert city links
def insert_city_links(city_links):
    conn = get_connection()
    cursor = conn.cursor()

    for item in city_links:
        cursor.execute(
            "SELECT id FROM cities WHERE city_key=%s",
            (item["city_key"],)
        )
        city_id = cursor.fetchone()[0]

        cursor.execute("""
        INSERT INTO city_links (city_id, url)
        VALUES (%s, %s)
        ON DUPLICATE KEY UPDATE url=VALUES(url)
        """, (city_id, item["url"]))

    conn.commit()

    cursor.close()
    conn.close()

#insert dealers
def insert_dealers(dealers):
    conn = get_connection()
    cursor = conn.cursor()

    query = """
    INSERT INTO dealers
    (city_id, dealer_name, address, phone, latitude, longitude, dealer_type)
    VALUES (
        (SELECT id FROM cities WHERE city_key = %s),
        %s, %s, %s, %s, %s, %s
    )
    ON DUPLICATE KEY UPDATE
        address = VALUES(address),
        phone = VALUES(phone)
    """

    values = []

    for d in dealers:
        values.append((
            d["city_key"],          
            d["dealer_name"],
            d["address"],
            d["phone"],
            d["latitude"],
            d["longitude"],
            d["dealer_type"]
        ))

    cursor.executemany(query, values)
    conn.commit()

    cursor.close()
    conn.close()

    print("Inserted dealers:", len(values))


def main():
    # Step 1: get state-city data
    states = get_state_city_data()

    # Step 2: insert states
    insert_states(states)

    # Step 3: insert cities
    insert_cities(states)

    # Step 4: generate and insert city links
    city_links = generate_city_links(states)
    insert_city_links(city_links)

    # Step 5: collect dealer data
    all_dealers = []

    for item in city_links:
        print(f"Fetching: {item['state']} - {item['city']}")

        data = get_dealers(item["state_key"], item["city_key"])

        
        if not data or "data" not in data:
            print("No data for:", item["city"])
            continue

        dealers = extract_dealers(
            data,
            item["state"],
            item["city"],
            item["state_key"],
            item["city_key"]
        )

        all_dealers.extend(dealers)

    print("Total dealers:", len(all_dealers))

    # Step 6: insert dealers 
    insert_dealers(all_dealers)

    # Step 7: save JSON
    with open("dealers.json", "w") as f:
        json.dump(all_dealers, f, indent=4)

    print("Done")

if __name__ == "__main__":
    main()