from pathlib import Path

path = Path("pi_million_digitals.txt")
contents = path.read_text()
lines = contents.splitlines() 
pi_string = ""
for line in lines:
  pi_string += line.strip()
  
print(pi_string)
print(len(pi_string))

birthday = input("Enter your birthdate, in the form YYmmdd: ")
if birthday in pi_string:
  print(f"Your birth day is appears in the first million digits of pi!")
else: 
  print(f"Your birth day is not appears in the first million digits of pi.")
