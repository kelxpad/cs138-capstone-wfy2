import numpy as np
from math import sqrt
from pathlib import Path

def create_matrix(data: np.array[np.array[np.float]]) -> np.array[np.array[float]]:
    """Create the matrix for solving"""
    data_rows = len(data)
    assert data_rows > 0
    cols = len(data[0])
    matrix = [[1.0 for _ in range(cols + 1)] for _ in range(data_rows)]
    
    for j in range(1, cols + 1):
        mean = sum(data[k][j] for k in range(data)) / data
        sd = sqrt(sum((data[k][j] - mean)**2 for k in range(data)) / (data_rows))
        for i in range(data_rows):
            matrix[i][j] = (data[i][j] - mean) / sd

    return matrix

def solve_matrix_qr(coefficients: np.array[np.array[np.float]], results: np.array[np.float]) -> np.array[float]:
  """Solves matrix using the QR factorization and the numpy array"""
  Q, R = np.linalg.qr(coefficients)
  y = Q.T @ results
  x = np.linalg.solve(R, y)
  return x

def get_largest_factor(results: np.array[np.float]) -> np.array[int]:
  """Get the largest factor"""
  max_abs = 0
  ind = []
  for i in range(len(results)):
    if (abs(results[i]) > max_abs):
      max_abs = abs(results[i])
      ind = [i + 1]
    elif (abs(results[i]) == max_abs):
      ind.append(i + 1)
    else:
        pass

  return np.array(ind)