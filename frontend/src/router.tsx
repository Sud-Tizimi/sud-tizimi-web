import { createBrowserRouter, Navigate } from 'react-router-dom';
import { Login } from '@/auth/Login';
import { Register } from '@/auth/Register';
import { CaseForm } from '@/cases/CaseForm';
import { CasePage } from '@/cases/CasePage';
import { Home } from '@/cases/Home';
import { Documents } from '@/documents/Documents';
import { ReadScan } from '@/documents/ReadScan';
import { Hearings } from '@/hearings/Hearings';
import { Shell } from '@/shell/Shell';
import { Crash } from '@/shell/Crash';

export const router = createBrowserRouter([
  { path: '/login', element: <Login />, errorElement: <Crash /> },
  { path: '/register', element: <Register />, errorElement: <Crash /> },
  {
    path: '/',
    element: <Shell />,
    errorElement: <Crash />,
    children: [
      { index: true, element: <Navigate to="/cases" replace /> },
      { path: 'cases', element: <Home /> },
      { path: 'cases/new', element: <CaseForm /> },
      { path: 'cases/:id', element: <CasePage /> },
      { path: 'cases/:id/edit', element: <CaseForm /> },
      { path: 'hearings', element: <Hearings /> },
      { path: 'documents', element: <Documents /> },
      { path: 'documents/scan', element: <ReadScan /> },
      { path: '*', element: <Navigate to="/cases" replace /> },
    ],
  },
]);
