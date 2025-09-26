# Global list to collect validation tasks
GLOBAL_VALIDATION_TASKS = []


import dask
from dask import delayed
from dask.callbacks import Callback
import time
# Define individual task functions
class LogCallback(Callback):
    def _start(self, dsk):
        print("[DASK] Workflow started.")
    def _pretask(self, key, dsk, state):
        print(f"[DASK] Task started: {key}")
    def _posttask(self, key, result, dsk, state, id):
        print(f"[DASK] Task finished: {key}")
    def _finish(self, dsk, state, errored):
        print("[DASK] Workflow finished.")


# @delayed
# def dummy_validation_1(x):
#     print(f"Validation 1: Checking {x}")
#     time.sleep(0.5)
#     print(f"Validation 1 passed for {x}")
#     return True

# @delayed
# def dummy_validation_2(x):
#     print(f"Validation 2: Checking {x}")
#     time.sleep(0.5)
#     print(f"Validation 2 passed for {x}")
#     return True


# Define individual task functions
@delayed
def square_number(x):
    """Task 1: Square the input number"""
    print(f"Task 1: Squaring {x}")
    time.sleep(1)  # Simulate some computation time
    result = x ** 2
    print(f"Task 1 result: {x}^2 = {result}")
    return result

@delayed
def multiply_by_two(x):
    """Task 2: Multiply by 2"""
    print(f"Task 2: Multiplying {x} by 2")
    time.sleep(1)  # Simulate some computation time
    result = x * 2
    print(f"Task 2 result: {x} * 2 = {result}")
    return result

@delayed
def multiply_by_three(x):
    """Task 3: Multiply by 3"""
    print(f"Task 3: Multiplying {x} by 3")
    time.sleep(1)  # Simulate some computation time
    result = x * 3
    print(f"Task 3 result: {x} * 3 = {result}")
    return result

@delayed
def add_results(a, b):
    """Final task: Add the results from Task 2 and Task 3"""
    print(f"Final Task: Adding {a} + {b}")
    result = a + b
    print(f"Final result: {a} + {b} = {result}")
    return result

def create_dask_workflow(input_number):
    """Create and execute the Dask workflow"""
    print(f"Starting Dask workflow with input: {input_number}")
    print("=" * 50)
    
    # Task 1: Square the number and run validations (as normal functions)
    def validation1(x):
        print(f"Validation 1: Checking {x}")
        time.sleep(0.5)
        print(f"Validation 1 passed for {x}")
        return True

    def validation2(x):
        print(f"Validation 2: Checking {x}")
        time.sleep(0.5)
        print(f"Validation 2 passed for {x}")
        return True
    
    squared = square_number(input_number)

    # Validations after squaring
    validation_tasks_after_square = [dask.delayed(f)(squared) for f in [validation1, validation2]]

    multiplied_by_2 = multiply_by_two(squared)
    multiplied_by_3 = multiply_by_three(squared)

    # Validations after multiplying by two
    validation_tasks_after_mult2 = [dask.delayed(f)(multiplied_by_2) for f in [validation1, validation2]]

    final_result = add_results(multiplied_by_2, multiplied_by_3)

    # Ensure all validations are run by making final_result depend on them
    return dask.delayed(lambda x, *args: x)(
        final_result, *validation_tasks_after_square, *validation_tasks_after_mult2
    )

def visualize_task_graph(workflow):
    """Visualize the task graph (optional - requires graphviz)"""
    try:
        workflow.visualize('Dask_experimentation/dask_workflow.png')
        print("Task graph saved as 'dask_workflow.png'")
    except ImportError:
        print("Graphviz not installed. Skipping visualization.")
        print("To install: pip install graphviz")

if __name__ == "__main__":
    # Input number for the workflow
    input_num = 5

    print("Creating Dask workflow...")
    workflow = create_dask_workflow(input_num)

    # Visualize the task graph (optional)
    visualize_task_graph(workflow)

    print("\nExecuting workflow...")
    start_time = time.time()

    # Register the custom callback for logging
    with LogCallback():
        # Execute the workflow
        result = workflow.compute()

    end_time = time.time()

    print("=" * 50)
    print(f"Workflow completed!")
    print(f"Input: {input_num}")
    print(f"Final result: {result}")
    print(f"Execution time: {end_time - start_time:.2f} seconds")

    # Let's also show the step-by-step calculation for verification
    print("\nStep-by-step verification:")
    print(f"1. Square {input_num}: {input_num}^2 = {input_num**2}")
    print(f"2. Multiply by 2: {input_num**2} * 2 = {input_num**2 * 2}")
    print(f"3. Multiply by 3: {input_num**2} * 3 = {input_num**2 * 3}")
    print(f"4. Add results: {input_num**2 * 2} + {input_num**2 * 3} = {input_num**2 * 2 + input_num**2 * 3}")
