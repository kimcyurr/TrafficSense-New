from ultralytics import YOLO
import cv2
import numpy as np

from sort.sort import Sort
from util import get_car, read_license_plate, write_csv

results = {}

mot_tracker = Sort()

# Load models
vehicle_model = YOLO("runs/detect/violation_v3/weights/best.pt")
print(vehicle_model.names)